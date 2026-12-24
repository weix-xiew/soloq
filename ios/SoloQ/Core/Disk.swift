import Foundation

/// Where things live on the phone.
enum Disk {
    static let root: URL = {
        let url = URL.applicationSupportDirectory.appending(path: "SoloQ", directoryHint: .isDirectory)
        for folder in ["core/music", "core/covers", "core/cache"] {
            try? FileManager.default.createDirectory(at: url.appending(path: folder), withIntermediateDirectories: true)
        }
        // The list of songs and the playlists are worth a place in the iCloud backup. The music can be downloaded again.
        backUp(url, true)
        for folder in ["core/music", "core/cache"] { backUp(url.appending(path: folder, directoryHint: .isDirectory), false) }
        return url
    }()

    private static func backUp(_ folder: URL, _ wanted: Bool) {
        var folder = folder, values = URLResourceValues()
        values.isExcludedFromBackup = !wanted
        try? folder.setResourceValues(values)
    }

    /// Belongs to the core: its database, `music` and `covers`.
    static let core = root.appending(path: "core", directoryHint: .isDirectory)
    static let state = root.appending(path: "state.json")
    static let player = root.appending(path: "player.json")
    static func cover(_ id: String) -> URL { core.appending(path: "covers/\(id).jpg") }

    static func exists(_ url: URL) -> Bool { FileManager.default.fileExists(atPath: url.path) }

    static func size(_ url: URL) -> Int { (try? url.resourceValues(forKeys: [.fileSizeKey]))?.fileSize ?? 0 }

    static var freeBytes: Int64 {
        let values = try? root.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey])
        return values?.volumeAvailableCapacityForImportantUsage ?? 0
    }
}
