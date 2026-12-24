import CryptoKit
import Foundation
import os

let log = Logger(subsystem: "SoloQ", category: "copying")

/// How to reach SoloQ on the computer; comes from the QR code.
struct Connection: Codable, Equatable {
    var hosts: [String]
    var port: Int
    let key: String
    var name: String

    /// `soloq://pair?h=192.168.1.20,PC.local&p=48620&k=<key>&n=PC`
    init?(link: String) {
        guard let parts = URLComponents(string: link.trimmingCharacters(in: .whitespacesAndNewlines)),
              parts.scheme?.lowercased() == "soloq", parts.host == "pair" else { return nil }
        let values = Dictionary((parts.queryItems ?? []).map { ($0.name, $0.value ?? "") }, uniquingKeysWith: { first, _ in first })
        let hosts = (values["h"] ?? "").split(separator: ",").map(String.init)
        guard !hosts.isEmpty, let port = Int(values["p"] ?? ""), (1...65535).contains(port),
              let key = values["k"], Connection.bytes(key)?.count == 16 else { return nil }
        self.hosts = hosts
        self.port = port
        self.key = key
        name = values["n"].flatMap { $0.isEmpty ? nil : $0 } ?? hosts[0]
    }

    /// The key never travels; the computer makes the same signature and compares them.
    func signature(_ method: String, _ target: String, _ body: Data = Data()) -> String {
        let hash = SHA256.hash(data: body).hex
        let code = HMAC<SHA256>.authenticationCode(
            for: Data("\(method)\n\(target)\n\(hash)".utf8), using: SymmetricKey(data: Connection.bytes(key) ?? Data())
        )
        return code.hex
    }

    private static func bytes(_ key: String) -> Data? {
        let plain = key.replacingOccurrences(of: "-", with: "+").replacingOccurrences(of: "_", with: "/")
        return Data(base64Encoded: plain + String(repeating: "=", count: (4 - plain.count % 4) % 4))
    }
}

private extension Sequence where Element == UInt8 {
    var hex: String { map { String(format: "%02x", $0) }.joined() }
}

enum LinkError: LocalizedError {
    case unreachable(String)
    case refused(String)
    case gone
    case full(Int64)

    var errorDescription: String? {
        switch self {
        case .unreachable(let name):
            "Can't find \(name). Check that SoloQ is open there and that both are on the same Wi-Fi. If iOS asked about the local network, allow it in Settings, Privacy & Security, Local Network."
        case .refused(let message): message
        case .gone: "The computer doesn't have this any more."
        case .full(let missing):
            "There isn't enough space on this iPhone. Free up about \(missing.formatted(.byteCount(style: .file))) and try again."
        }
    }
}

/// The computer, once one of its addresses has answered.
struct Computer {
    let connection: Connection
    let host: String

    private static let session: URLSession = {
        let settings = URLSessionConfiguration.ephemeral
        settings.timeoutIntervalForRequest = 20
        settings.allowsCellularAccess = false
        settings.httpMaximumConnectionsPerHost = 4
        return URLSession(configuration: settings)
    }()

    /// Tries all addresses at the same time and takes the first that answers.
    static func find(_ connection: Connection) async throws -> Computer {
        let answer = await withTaskGroup(of: Result<Computer, Error>.self) { group in
            for host in connection.hosts {
                group.addTask {
                    let computer = Computer(connection: connection, host: host)
                    do {
                        _ = try await computer.data("/phone/hello", timeout: 5)
                        return .success(computer)
                    } catch {
                        return .failure(error)
                    }
                }
            }
            var refusal: Error?
            var reasons: [String] = []
            for await result in group {
                switch result {
                case .success(let computer):
                    group.cancelAll()
                    return Result<Computer, Error>.success(computer)
                case .failure(let error):
                    if case LinkError.refused = error { refusal = error }
                    reasons.append((error as NSError).localizedDescription + " (\((error as NSError).code))")
                }
            }
            log.error("No address answered: \(reasons.joined(separator: ", "), privacy: .public)")
            return .failure(refusal ?? LinkError.unreachable(connection.name))
        }
        return try answer.get()
    }

    func data(_ target: String, timeout: TimeInterval? = nil) async throws -> Data {
        let (data, response) = try await Computer.session.data(for: request("GET", target, timeout: timeout))
        try check(response, data)
        return data
    }

    func post(_ target: String, _ body: Data) async throws {
        let (data, response) = try await Computer.session.data(for: request("POST", target, body))
        try check(response, data)
    }

    /// Saves the answer to a temporary file, which the caller has to move away.
    func file(_ target: String) async throws -> URL {
        let (file, response) = try await Computer.session.download(for: request("GET", target))
        do {
            try check(response, Data())
        } catch {
            try? FileManager.default.removeItem(at: file)
            throw error
        }
        return file
    }

    private func request(_ method: String, _ target: String, _ body: Data = Data(), timeout: TimeInterval? = nil) throws -> URLRequest {
        guard let url = URL(string: "http://\(host):\(connection.port)\(target)") else { throw LinkError.unreachable(connection.name) }
        var request = URLRequest(url: url)
        request.httpMethod = method
        if let timeout { request.timeoutInterval = timeout }
        if method != "GET" { request.httpBody = body }
        request.setValue(connection.signature(method, target, body), forHTTPHeaderField: "X-SoloQ-Sign")
        request.setValue("iPhone", forHTTPHeaderField: "X-SoloQ-Phone")
        return request
    }

    private func check(_ response: URLResponse, _ data: Data) throws {
        switch (response as? HTTPURLResponse)?.statusCode ?? 0 {
        case 200..<300: return
        case 403: throw LinkError.refused("The computer doesn't know this iPhone any more. Scan the code in SoloQ on the computer again.")
        case 404: throw LinkError.gone
        default:
            struct Problem: Decodable { let message: String }
            let message = (try? JSONDecoder().decode(Problem.self, from: data))?.message
            throw LinkError.refused(message ?? "SoloQ on the computer couldn't answer. Try again.")
        }
    }
}
