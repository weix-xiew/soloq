import Foundation

/// Where the music lives on the phone. Everything can be copied again, so none of it goes to the iCloud backup.
enum Disk {
    static let root: URL = {
        var url = URL.applicationSupportDirectory.appending(path: "SoloQ", directoryHint: .isDirectory)
        for folder in ["music", "covers", "lyrics"] {
            try? FileManager.default.createDirectory(at: url.appending(path: folder), withIntermediateDirectories: true)
        }
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        try? url.setResourceValues(values)
        return url
    }()

    static let state = root.appending(path: "library.json")
    static func music(_ id: Int) -> URL { root.appending(path: "music/\(id).mp3") }
    static func cover(_ id: String) -> URL { root.appending(path: "covers/\(id).jpg") }
    static func lyrics(_ id: Int) -> URL { root.appending(path: "lyrics/\(id).json") }

    static func exists(_ url: URL) -> Bool { FileManager.default.fileExists(atPath: url.path) }

    /// Puts a downloaded file in its place, over an older one.
    static func place(_ file: URL, at target: URL) throws {
        try? FileManager.default.removeItem(at: target)
        try FileManager.default.moveItem(at: file, to: target)
    }

    /// Deletes everything in a folder whose name isn't in `keep`.
    static func clean(_ folder: String, keep: Set<String>) {
        let url = root.appending(path: folder)
        for name in (try? FileManager.default.contentsOfDirectory(atPath: url.path)) ?? [] where !keep.contains(name) {
            try? FileManager.default.removeItem(at: url.appending(path: name))
        }
    }

    static var freeBytes: Int64 {
        let values = try? root.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey])
        return values?.volumeAvailableCapacityForImportantUsage ?? 0
    }
}
