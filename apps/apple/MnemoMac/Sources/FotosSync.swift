// =============================================================================
// FotosSync.swift -- tool "fotos_sync": Photos library -> Immich (ADR-0172)
// -----------------------------------------------------------------------------
// Switched on per installation on the page /mac (address, album); the Immich
// API key is the person's own and lives in this Mac's keychain -- so pictures
// land in their own Immich account and the key never reaches the Mnemosyneum.
//
// Per picture: the ORIGINAL resource (PhotoKit, network access allowed -- with
// "Optimize Mac Storage" originals live in iCloud), written to a temporary file,
// uploaded with POST /api/assets, temporary file deleted. Unmodified originals
// are the same bytes the Immich iPhone app uploads, so Immich answers
// "duplicate" for what it has. Done pictures are remembered locally
// (fotos-erledigt.json) so a run continues where the last one stopped.
// Before uploading: does the rest fit into Immich with 10 % to spare?
// Never deletes anything -- not in Photos/iCloud, not in Immich.
// =============================================================================
import Foundation
import Photos

struct FotosSync: Werkzeug {
    let name = "fotos_sync"
    let titel = "Fotos werden nach Immich übertragen"

    func ausfuehren(_ kontext: WerkzeugKontext, _ lauf: Lauf) async throws -> String {
        guard let f = kontext.antwort.fotos, f.aktiv else { throw ServerFehler(text: "Fotos nach Immich ist auf dem Server nicht eingeschaltet") }
        let schluessel = Einstellungen.immichSchluessel
        guard !schluessel.isEmpty else { throw ServerFehler(text: "Immich-API-Schlüssel fehlt (Einstellungen der Mac-App)") }
        let basis = f.immich_url.isEmpty ? "https://\(Einstellungen.serverHost):2443" : f.immich_url
        guard basis.hasPrefix("https://") else { throw ServerFehler(text: "Immich-Adresse muss mit https:// beginnen") }
        let immich = Immich(basis: basis, schluessel: schluessel)

        // --- Permission (asked once; afterwards macOS remembers) ------------------------
        let recht = await PHPhotoLibrary.requestAuthorization(for: .readWrite)
        guard recht == .authorized || recht == .limited else { throw ServerFehler(text: "Kein Zugriff auf die Fotos-Mediathek (Systemeinstellungen → Datenschutz → Fotos)") }

        // --- What is left to do, and does it fit? ---------------------------------------
        await MainActor.run { lauf.aktuell = "Mediathek lesen …"; lauf.ziel = "Immich · " + (URL(string: basis)?.host ?? basis) }
        var erledigt = Erledigt.laden()
        let alle = PHAsset.fetchAssets(with: PHFetchOptions())
        var offen: [(PHAsset, PHAssetResource, Int64)] = []
        var gesamt: Int64 = 0
        alle.enumerateObjects { asset, _, _ in
            guard let res = Self.original(asset) else { return }
            let groesse = (res.value(forKey: "fileSize") as? Int64) ?? 0   // known for iCloud originals too
            gesamt += groesse
            if !erledigt.ids.contains(asset.localIdentifier) { offen.append((asset, res, groesse)) }
        }
        let offenBytes = offen.reduce(Int64(0)) { $0 + $1.2 }
        Zustand.setzen("fotos_gb", ICloudSync.gb(gesamt))
        let frei = try await immich.freierPlatz()
        guard Double(offenBytes) < Double(frei) * 0.9 else {
            throw ServerFehler(text: "Zu wenig Platz in Immich: noch \(ICloudSync.gb(offenBytes)) zu übertragen, \(ICloudSync.gb(frei)) frei")
        }
        let anzahl = offen.count                     // a let copy: a captured var trips Swift 6's checks
        await MainActor.run { lauf.dateienGesamt = anzahl; lauf.bytesGesamt = offenBytes }

        // --- Upload one by one ----------------------------------------------------------
        var neu = 0, doppelt = 0, ids: [String] = []
        let temp = FileManager.default.temporaryDirectory.appendingPathComponent("mnemo-foto", isDirectory: true)
        try? FileManager.default.createDirectory(at: temp, withIntermediateDirectories: true)
        for (asset, res, groesse) in offen {
            try Task.checkCancellation()
            let datei = temp.appendingPathComponent(UUID().uuidString + "-" + res.originalFilename)
            defer { try? FileManager.default.removeItem(at: datei) }
            try await Self.schreiben(res, nach: datei)
            let (id, istNeu) = try await immich.hochladen(datei, asset: asset, name: res.originalFilename)
            if istNeu { neu += 1 } else { doppelt += 1 }
            ids.append(id)
            erledigt.ids.insert(asset.localIdentifier)
            if (neu + doppelt) % 50 == 0 { erledigt.speichern() }        // survive a closed lid
            await MainActor.run { lauf.dateienFertig += 1; lauf.bytesFertig += groesse; lauf.aktuell = res.originalFilename }
        }
        erledigt.speichern()
        if !f.album.isEmpty && !ids.isEmpty { try await immich.insAlbum(f.album, ids) }
        Zustand.setzen("letzte_fotos", ISO8601DateFormatter().string(from: Date()))
        return "\(neu) neu in Immich, \(doppelt) waren schon da (Mediathek \(ICloudSync.gb(gesamt)))"
    }

    /// The unmodified original: the photo or video resource, not an edited rendering.
    private static func original(_ asset: PHAsset) -> PHAssetResource? {
        let res = PHAssetResource.assetResources(for: asset)
        return res.first { $0.type == .photo || $0.type == .video } ?? res.first
    }

    private static func schreiben(_ res: PHAssetResource, nach url: URL) async throws {
        let optionen = PHAssetResourceRequestOptions()
        optionen.isNetworkAccessAllowed = true          // download the original from iCloud if needed
        try await PHAssetResourceManager.default().writeData(for: res, toFile: url, options: optionen)
    }
}

// --- Local memory of uploaded pictures -------------------------------------------------
private struct Erledigt: Codable {
    var ids: Set<String> = []
    static let datei = Pfade.appOrdner.appendingPathComponent("fotos-erledigt.json")
    static func laden() -> Erledigt {
        (try? JSONDecoder().decode(Erledigt.self, from: Data(contentsOf: datei))) ?? Erledigt()
    }
    func speichern() { try? JSONEncoder().encode(self).write(to: Self.datei, options: .atomic) }
}

// --- Immich API ----------------------------------------------------------------------
private struct Immich {
    let basis: String
    let schluessel: String

    private func anfrage(_ pfad: String, methode: String = "GET", typ: String? = nil, koerper: Data? = nil) async throws -> (Data, Int) {
        guard let url = URL(string: basis + pfad) else { throw ServerFehler(text: "Immich-Adresse ungültig") }
        var r = URLRequest(url: url, timeoutInterval: 300)
        r.httpMethod = methode
        r.setValue(schluessel, forHTTPHeaderField: "x-api-key")
        if let typ { r.setValue(typ, forHTTPHeaderField: "Content-Type") }
        r.httpBody = koerper
        let (daten, antwort) = try await MnemoVertrauen.shared.session.data(for: r)
        return (daten, (antwort as? HTTPURLResponse)?.statusCode ?? 0)
    }

    func freierPlatz() async throws -> Int64 {
        let (daten, code) = try await anfrage("/api/server/storage")
        guard code == 200, let j = try JSONSerialization.jsonObject(with: daten) as? [String: Any],
              let frei = j["diskAvailableRaw"] as? NSNumber else { throw ServerFehler(text: "Immich antwortet nicht (\(code)) – Adresse/Schlüssel prüfen") }
        return frei.int64Value
    }

    /// Upload one file; returns (Immich asset id, true if new / false if Immich had it).
    func hochladen(_ datei: URL, asset: PHAsset, name: String) async throws -> (String, Bool) {
        let iso = ISO8601DateFormatter()
        let erstellt = iso.string(from: asset.creationDate ?? Date())
        let geaendert = iso.string(from: asset.modificationDate ?? asset.creationDate ?? Date())
        let grenze = "mnemo-" + UUID().uuidString
        var k = Data()
        func feld(_ n: String, _ w: String) { k.append("--\(grenze)\r\nContent-Disposition: form-data; name=\"\(n)\"\r\n\r\n\(w)\r\n".data(using: .utf8)!) }
        feld("deviceAssetId", asset.localIdentifier)
        feld("deviceId", "mnemosyneum-mac")
        feld("fileCreatedAt", erstellt)
        feld("fileModifiedAt", geaendert)
        let sauber = name.replacingOccurrences(of: "\"", with: "")
        k.append("--\(grenze)\r\nContent-Disposition: form-data; name=\"assetData\"; filename=\"\(sauber)\"\r\nContent-Type: application/octet-stream\r\n\r\n".data(using: .utf8)!)
        // Videos can be several GB: the multipart body is assembled in a file and
        // streamed from disk instead of being held in memory.
        let koerperDatei = datei.appendingPathExtension("upload")
        defer { try? FileManager.default.removeItem(at: koerperDatei) }
        FileManager.default.createFile(atPath: koerperDatei.path, contents: k)
        let aus = try FileHandle(forWritingTo: koerperDatei)
        try aus.seekToEnd()
        let ein = try FileHandle(forReadingFrom: datei)
        while let stueck = try ein.read(upToCount: 8 << 20), !stueck.isEmpty { try aus.write(contentsOf: stueck) }
        try ein.close()
        try aus.write(contentsOf: "\r\n--\(grenze)--\r\n".data(using: .utf8)!)
        try aus.close()
        guard let url = URL(string: basis + "/api/assets") else { throw ServerFehler(text: "Immich-Adresse ungültig") }
        var r = URLRequest(url: url, timeoutInterval: 3600)
        r.httpMethod = "POST"
        r.setValue(schluessel, forHTTPHeaderField: "x-api-key")
        r.setValue("multipart/form-data; boundary=\(grenze)", forHTTPHeaderField: "Content-Type")
        let (daten, antwort) = try await MnemoVertrauen.shared.session.upload(for: r, fromFile: koerperDatei)
        let code = (antwort as? HTTPURLResponse)?.statusCode ?? 0
        guard code == 200 || code == 201, let j = try JSONSerialization.jsonObject(with: daten) as? [String: Any],
              let id = j["id"] as? String else { throw ServerFehler(text: "Immich-Upload fehlgeschlagen (\(code))") }
        return (id, (j["status"] as? String) != "duplicate")
    }

    /// Put the uploaded pictures into an album (created if missing).
    func insAlbum(_ name: String, _ ids: [String]) async throws {
        let (daten, _) = try await anfrage("/api/albums")
        let alben = (try JSONSerialization.jsonObject(with: daten) as? [[String: Any]]) ?? []
        var albumId = alben.first { ($0["albumName"] as? String) == name }?["id"] as? String
        if albumId == nil {
            let (d, _) = try await anfrage("/api/albums", methode: "POST", typ: "application/json",
                                           koerper: try JSONSerialization.data(withJSONObject: ["albumName": name]))
            albumId = (try JSONSerialization.jsonObject(with: d) as? [String: Any])?["id"] as? String
        }
        guard let albumId else { return }
        for teil in stride(from: 0, to: ids.count, by: 500) {
            let stueck = Array(ids[teil..<min(teil + 500, ids.count)])
            _ = try await anfrage("/api/albums/\(albumId)/assets", methode: "PUT", typ: "application/json",
                                  koerper: try JSONSerialization.data(withJSONObject: ["ids": stueck]))
        }
    }
}
