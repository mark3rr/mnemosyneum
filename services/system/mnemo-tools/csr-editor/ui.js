// ui.js - Steuerung der Oberfläche für openssl req Generator
import { zerlegeBefehl } from './befehl.js';
import { generateKeyPair, createCsr, exportPrivateKeyPem, importPrivateKey } from './csr.js';

const befehlEingabe = document.getElementById('befehl-eingabe');
const zerlegenButton = document.getElementById('zerlegen');
const fehlerAnzeige = document.getElementById('fehler');

const feldC = document.getElementById('feld-C');
const feldST = document.getElementById('feld-ST');
const feldL = document.getElementById('feld-L');
const feldO = document.getElementById('feld-O');
const feldOU = document.getElementById('feld-OU');
const feldCN = document.getElementById('feld-CN');
const feldEmailAddress = document.getElementById('feld-emailAddress');

const sansContainer = document.getElementById('sans');
const sanHinzufuegenButton = document.getElementById('san-hinzufuegen');

const modusNeu = document.querySelector('input[name="modus"][value="neu"]');
const modusVorhanden = document.querySelector('input[name="modus"][value="vorhanden"]');

const schluesselTyp = document.getElementById('schluessel-typ');
const schluesselEingabe = document.getElementById('schluessel-eingabe');
const schluesselStatus = document.getElementById('schluessel-status');

const erzeugenButton = document.getElementById('erzeugen');
const downloadCsr = document.getElementById('download-csr');
const downloadKey = document.getElementById('download-key');
const ergebnis = document.getElementById('ergebnis');

let aktuelleDaten = null;
let aktuellerSchluessel = null;

// SAN-Zeilen hinzufügen
sanHinzufuegenButton.addEventListener('click', () => {
  const sanDiv = document.createElement('div');
  sanDiv.className = 'san';
  
  const typSelect = document.createElement('select');
  typSelect.className = 'san-typ';
  typSelect.innerHTML = `
    <option value="dns">DNS</option>
    <option value="ip">IP</option>
    <option value="email">Email</option>
  `;
  
  const wertInput = document.createElement('input');
  wertInput.type = 'text';
  wertInput.className = 'san-wert';
  
  const entfernenButton = document.createElement('button');
  entfernenButton.className = 'san-entfernen';
  entfernenButton.textContent = 'Entfernen';
  
  sanDiv.appendChild(typSelect);
  sanDiv.appendChild(wertInput);
  sanDiv.appendChild(entfernenButton);
  
  sansContainer.appendChild(sanDiv);
  
  // Entfernen-Button für neue Zeile
  entfernenButton.addEventListener('click', () => {
    sanDiv.remove();
  });
});

// Zerlegen Button
zerlegenButton.addEventListener('click', () => {
  try {
    const text = befehlEingabe.value;
    if (!text.trim()) {
      fehlerAnzeige.textContent = 'Bitte geben Sie einen Befehl ein.';
      return;
    }
    
    const ergebnis = zerlegeBefehl(text);
    aktuelleDaten = ergebnis;
    
    // Felder füllen
    feldC.value = ergebnis.subject.C || '';
    feldST.value = ergebnis.subject.ST || '';
    feldL.value = ergebnis.subject.L || '';
    feldO.value = ergebnis.subject.O || '';
    feldOU.value = ergebnis.subject.OU ? ergebnis.subject.OU.join(', ') : '';
    feldCN.value = ergebnis.subject.CN || '';
    feldEmailAddress.value = ergebnis.subject.emailAddress || '';
    
    // SAN-Zeilen neu aufbauen
    sansContainer.innerHTML = '';
    (ergebnis.sans || []).forEach(san => {
      const sanDiv = document.createElement('div');
      sanDiv.className = 'san';
      
      const typSelect = document.createElement('select');
      typSelect.className = 'san-typ';
      typSelect.innerHTML = `
        <option value="dns" ${san.type === 'dns' ? 'selected' : ''}>DNS</option>
        <option value="ip" ${san.type === 'ip' ? 'selected' : ''}>IP</option>
        <option value="email" ${san.type === 'email' ? 'selected' : ''}>Email</option>
      `;
      
      const wertInput = document.createElement('input');
      wertInput.type = 'text';
      wertInput.className = 'san-wert';
      wertInput.value = san.value;
      
      const entfernenButton = document.createElement('button');
      entfernenButton.className = 'san-entfernen';
      entfernenButton.textContent = 'Entfernen';
      
      sanDiv.appendChild(typSelect);
      sanDiv.appendChild(wertInput);
      sanDiv.appendChild(entfernenButton);
      
      sansContainer.appendChild(sanDiv);
      
      // Entfernen-Button für neue Zeile
      entfernenButton.addEventListener('click', () => {
        sanDiv.remove();
      });
    });
    
    // Schlüsseltyp setzen
    if (ergebnis.schluessel.art === 'vorhanden') {
      modusVorhanden.checked = true;
      schluesselTyp.disabled = true;
      schluesselEingabe.disabled = false;
      schluesselStatus.textContent = '';
    } else {
      modusNeu.checked = true;
      schluesselTyp.disabled = false;
      schluesselEingabe.disabled = true;
      
      // Schlüsseltyp aus Befehl setzen
      if (ergebnis.schluessel.type === 'RSA') {
        schluesselTyp.value = `RSA-${ergebnis.schluessel.bits}`;
      } else if (ergebnis.schluessel.type === 'EC') {
        schluesselTyp.value = `EC-${ergebnis.schluessel.curve}`;
      }
    }
    
    // Dateinamen merken
    const keyout = ergebnis.keyout || '';
    const out = ergebnis.out || '';
    
    fehlerAnzeige.textContent = '';
  } catch (error) {
    fehlerAnzeige.textContent = error.message;
  }
});

// Erzeugen Button
erzeugenButton.addEventListener('click', async () => {
  try {
    if (!aktuelleDaten) {
      fehlerAnzeige.textContent = 'Bitte zerlegen Sie zuerst einen Befehl.';
      return;
    }
    
    // Felder auslesen
    const subject = {
      C: feldC.value,
      ST: feldST.value,
      L: feldL.value,
      O: feldO.value,
      OU: feldOU.value ? feldOU.value.split(',').map(s => s.trim()).filter(s => s) : [],
      CN: feldCN.value,
      emailAddress: feldEmailAddress.value
    };
    
    // SAN auslesen (leere Zeilen ignorieren)
    const sans = [];
    document.querySelectorAll('.san').forEach(row => {
      const typSelect = row.querySelector('.san-typ');
      const wertInput = row.querySelector('.san-wert');
      
      if (wertInput.value.trim()) {
        sans.push({
          type: typSelect.value,
          value: wertInput.value.trim()
        });
      }
    });
    
    // Modus prüfen
    const modus = document.querySelector('input[name="modus"]:checked').value;
    
    let keyPair = aktuellerSchluessel;
    
    if (modus === 'neu') {
      // Neuer Schlüssel
      const typ = schluesselTyp.value;
      
      let spec;
      if (typ.startsWith('RSA-')) {
        const bits = parseInt(typ.substring(4));
        spec = { type: "RSA", bits };
      } else if (typ.startsWith('EC-')) {
        const curve = typ.substring(3);
        spec = { type: "EC", curve };
      }
      
      keyPair = await generateKeyPair(spec);
      aktuellerSchluessel = keyPair;
      
      // Schlüssel herunterladen
      const pem = await exportPrivateKeyPem(keyPair.privateKey);
      downloadKey.href = URL.createObjectURL(new Blob([pem], { type: 'application/x-pem-file' }));
      downloadKey.download = aktuelleDaten.keyout || 'private.key';
    } else {
      // Vorhandener Schlüssel
      const pem = schluesselEingabe.value;
      if (!pem) {
        fehlerAnzeige.textContent = 'Bitte geben Sie einen Schlüssel ein.';
        return;
      }
      
      try {
        keyPair = await importPrivateKey(pem);
        aktuellerSchluessel = keyPair;
        
        // Status anzeigen
        const alg = keyPair.publicKey.algorithm;
        schluesselStatus.textContent = `${alg.name} ${alg.modulusLength || alg.namedCurve} geladen`;
      } catch (e) {
        fehlerAnzeige.textContent = 'Schlüssel ungültig';
        return;
      }
    }
    
    // CSR erzeugen
    const csr = await createCsr({ subject, sans }, keyPair);
    ergebnis.value = csr;
    
    // CSR herunterladen
    downloadCsr.href = URL.createObjectURL(new Blob([csr], { type: 'application/x-pem-file' }));
    downloadCsr.download = aktuelleDaten.out || 'request.csr';
    
    fehlerAnzeige.textContent = '';
  } catch (error) {
    fehlerAnzeige.textContent = error.message;
  }
});
