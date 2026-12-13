// ui.js - UI handling for CSR editor
// Imports csr.js to handle the logic

import { parseCsr, generateKeyPair, createCsr, exportPrivateKeyPem, importPrivateKey, keyMatchesCsr } from "./csr.js";

document.addEventListener('DOMContentLoaded', () => {
    // Elements
    const csrEingabe = document.getElementById('csr-eingabe');
    const aufteilenBtn = document.getElementById('aufteilen');
    const felderSection = document.getElementById('felder-section');
    const fehlerAnzeige = document.getElementById('fehler');
    
    const infoSignatur = document.getElementById('info-signatur');
    const infoSchluessel = document.getElementById('info-schluessel');
    const infoAlgorithmus = document.getElementById('info-algorithmus');
    
    const feldC = document.getElementById('feld-C');
    const feldST = document.getElementById('feld-ST');
    const feldL = document.getElementById('feld-L');
    const feldO = document.getElementById('feld-O');
    const feldOU = document.getElementById('feld-OU');
    const feldCN = document.getElementById('feld-CN');
    const feldEmailAddress = document.getElementById('feld-emailAddress');
    
    const sansContainer = document.getElementById('sans');
    const sanHinzufuegenBtn = document.getElementById('san-hinzufuegen');
    
    const modusNeu = document.querySelector('input[name="modus"][value="neu"]');
    const modusVorhanden = document.querySelector('input[name="modus"][value="vorhanden"]');
    const schluesselNeu = document.getElementById('schluessel-neu');
    const schluesselVorhanden = document.getElementById('schluessel-vorhanden');
    const schluesselTyp = document.getElementById('schluessel-typ');
    const schluesselEingabe = document.getElementById('schluessel-eingabe');
    const schluesselStatus = document.getElementById('schluessel-status');
    
    const erzeugenBtn = document.getElementById('erzeugen');
    const ergebnisAnzeige = document.getElementById('ergebnis');
    const downloadCsr = document.getElementById('download-csr');
    const downloadKey = document.getElementById('download-key');
    
    // State
    let currentCsrInfo = null;
let currentCsrPem = null;
    let currentKeyPair = null;
    
    // Event Listeners
    aufteilenBtn.addEventListener('click', parseCsrHandler);
    sanHinzufuegenBtn.addEventListener('click', addSanRow);
    modusNeu.addEventListener('change', toggleModus);
    modusVorhanden.addEventListener('change', toggleModus);
    erzeugenBtn.addEventListener('click', createCsrHandler);
    
    // Initialize
    toggleModus();
    
    async function parseCsrHandler() {
        clearError();
        const csrValue = csrEingabe.value.trim();
        
        if (!csrValue) {
            showError('Bitte geben Sie einen CSR ein.');
            return;
        }

        try {
            const result = await parseCsr(csrValue);
            currentCsrInfo = result;
            // Store the original PEM for later use
            currentCsrPem = csrValue;
            
            // Fill the form fields
            fillFormFields(result);
            
            // Show the result section
            felderSection.classList.remove('hidden');
            
            // Update info display
            updateInfoDisplay(result);
            
            // Clear any previous SANs
            sansContainer.innerHTML = '';
            
            // Add SAN rows
            if (result.sans && result.sans.length > 0) {
                result.sans.forEach(san => addSanRow(san.type, san.value));
            } else {
                addSanRow('dns', '');
            }
        } catch (error) {
            showError(`Fehler beim Parsen: ${error.message}`);
        }
    }
    
    function fillFormFields(csrInfo) {
        feldC.value = csrInfo.subject.C || '';
        feldST.value = csrInfo.subject.ST || '';
        feldL.value = csrInfo.subject.L || '';
        feldO.value = csrInfo.subject.O || '';
        feldOU.value = csrInfo.subject.OU ? csrInfo.subject.OU.join(', ') : '';
        feldCN.value = csrInfo.subject.CN || '';
        feldEmailAddress.value = csrInfo.subject.emailAddress || '';
    }
    
    function updateInfoDisplay(csrInfo) {
        infoSignatur.textContent = csrInfo.signatureValid ? 'gültig' : 'ungültig';
        if (csrInfo.publicKey.type === 'RSA') {
            infoSchluessel.textContent = `RSA ${csrInfo.publicKey.bits}`;
        } else {
            infoSchluessel.textContent = `EC ${csrInfo.publicKey.curve}`;
        }
        infoAlgorithmus.textContent = csrInfo.signatureAlgorithm;
    }
    
    function addSanRow(type = 'dns', value = '') {
        const row = document.createElement('div');
        row.className = 'san';
        
        row.innerHTML = `
            <select class="san-typ">
                <option value="dns" ${type === 'dns' ? 'selected' : ''}>DNS</option>
                <option value="ip" ${type === 'ip' ? 'selected' : ''}>IP</option>
                <option value="email" ${type === 'email' ? 'selected' : ''}>Email</option>
            </select>
            <input type="text" class="san-wert" value="${value}">
            <button class="san-entfernen">Entfernen</button>
        `;
        
        sansContainer.appendChild(row);
        
        // Add event listener to the remove button
        const removeBtn = row.querySelector('.san-entfernen');
        removeBtn.addEventListener('click', () => {
            row.remove();
        });
    }
    
    function toggleModus() {
        if (modusNeu.checked) {
            schluesselNeu.classList.remove('hidden');
            schluesselVorhanden.classList.add('hidden');
        } else {
            schluesselNeu.classList.add('hidden');
            schluesselVorhanden.classList.remove('hidden');
        }
    }
    
    async function createCsrHandler() {
        clearError();
        
        if (!currentCsrInfo) {
            showError('Bitte laden Sie zuerst einen CSR mit "Aufteilen".');
            return;
        }
        
        try {
            // Collect form data
            const subject = {
                C: feldC.value || '',
                ST: feldST.value || '',
                L: feldL.value || '',
                O: feldO.value || '',
                OU: feldOU.value ? feldOU.value.split(',').map(s => s.trim()) : [],
                CN: feldCN.value || '',
                emailAddress: feldEmailAddress.value || ''
            };
            
            // Collect SANs
            const sans = [];
            const sanRows = sansContainer.querySelectorAll('.san');
            sanRows.forEach(row => {
                const typeSelect = row.querySelector('.san-typ');
                const valueInput = row.querySelector('.san-wert');
                
                if (valueInput.value.trim()) {
                    sans.push({
                        type: typeSelect.value,
                        value: valueInput.value.trim()
                    });
                }
            });
            
            let newCsrPem;
            let keyPair;
            
            if (modusNeu.checked) {
                // Generate new key pair
                const keySpec = getKeySpec();
                keyPair = await generateKeyPair(keySpec);
                
                // Create CSR
                newCsrPem = await createCsr({ subject, sans }, keyPair);
                
                // Download private key
                const privateKeyPem = await exportPrivateKeyPem(keyPair.privateKey);
                downloadKey.href = URL.createObjectURL(new Blob([privateKeyPem], { type: 'text/plain' }));
                downloadKey.classList.remove('hidden');
            } else {
                // Use existing key
                const keyPem = schluesselEingabe.value.trim();
                
                if (!keyPem) {
                    showError('Bitte geben Sie einen privaten Schlüssel ein.');
                    return;
                }
                
                try {
                    keyPair = await importPrivateKey(keyPem);
                } catch (error) {
                    showError(`Fehler beim Importieren des Schlüssels: ${error.message}`);
                    return;
                }
                
                // Check if key matches CSR
                const matches = await keyMatchesCsr(keyPair, currentCsrPem);
                if (!matches) {
                    schluesselStatus.textContent = 'passt nicht';
                    schluesselStatus.style.color = 'red';
                    return;
                }
                
                schluesselStatus.textContent = 'Schlüssel passt zum CSR';
                schluesselStatus.style.color = 'green';
                
                // Create CSR
                newCsrPem = await createCsr({ subject, sans }, keyPair);
                
                downloadKey.classList.add('hidden');
            }
            
            // Display result
            ergebnisAnzeige.textContent = newCsrPem;
            downloadCsr.href = URL.createObjectURL(new Blob([newCsrPem], { type: 'text/plain' }));
            downloadCsr.classList.remove('hidden');
        } catch (error) {
            showError(`Fehler beim Erzeugen: ${error.message}`);
        }
    }
    
    function getKeySpec() {
        const value = schluesselTyp.value;
        switch (value) {
            case 'RSA-2048':
                return { type: 'RSA', bits: 2048 };
            case 'RSA-3072':
                return { type: 'RSA', bits: 3072 };
            case 'RSA-4096':
                return { type: 'RSA', bits: 4096 };
            case 'EC-P-256':
                return { type: 'EC', curve: 'P-256' };
            case 'EC-P-384':
                return { type: 'EC', curve: 'P-384' };
            default:
                return { type: 'RSA', bits: 2048 };
        }
    }
    
    function showError(message) {
        fehlerAnzeige.textContent = message;
    }
    
    function clearError() {
        fehlerAnzeige.textContent = '';
    }
});
