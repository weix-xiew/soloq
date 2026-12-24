import Foundation

/// SoloQ's core, the same Python code as on the computer. It runs inside the app and answers like a server would.
enum Engine {
    struct Event {
        let kind: String
        let data: Data
    }

    /// What the core couldn't do, in words for the user.
    struct Problem: LocalizedError, Decodable {
        let error: String
        let message: String
        var errorDescription: String? { message }
    }

    /// Everything that changes, also what was changed from here.
    static let events: AsyncStream<Event> = channel.stream
    private static let channel = AsyncStream.makeStream(of: Event.self)
    private static let queue = DispatchQueue(label: "core", qos: .userInitiated, attributes: .concurrent)

    /// One thread starts Python and then waits for news. It needs more stack than a dispatch queue has.
    private static let running = Task<Void, Error> {
        try await withCheckedThrowingContinuation { (done: CheckedContinuation<Void, Error>) in
            let thread = Thread {
                do {
                    _ = try PythonHost.call("start", with: Data(Disk.core.path.utf8))
                } catch {
                    done.resume(throwing: error)
                    return
                }
                done.resume()
                while autoreleasepool(invoking: listen) {}
            }
            thread.name = "core"
            thread.stackSize = 8 << 20
            thread.qualityOfService = .userInitiated
            thread.start()
        }
    }

    private static func listen() -> Bool {
        guard let news = try? PythonHost.call("next_event", with: Data()), let (head, data) = try? parts(news),
              let kind = head["event"] as? String else { return false }
        channel.continuation.yield(Event(kind: kind, data: data))
        return true
    }

    static func start() async throws { try await running.value }

    /// Asks the core. Throws a `Problem` when it refuses.
    @discardableResult
    static func send(_ method: String, _ path: String, _ query: [String: String] = [:], body: Data = Data()) async throws -> Data {
        try await start()
        let target = query.isEmpty ? path : path + "?" + query.map { "\($0.key.escaped)=\($0.value.escaped)" }.joined(separator: "&")
        let message = try JSONSerialization.data(withJSONObject: ["method": method, "path": target]) + Data("\n".utf8) + body
        let answer = try await withCheckedThrowingContinuation { (done: CheckedContinuation<Data, Error>) in
            queue.async { done.resume(with: Result { try PythonHost.call("request", with: message) }) }
        }
        let (head, data) = try parts(answer)
        guard let status = head["status"] as? Int, 200..<300 ~= status else {
            throw (try? JSONDecoder().decode(Problem.self, from: data)) ?? Problem(error: "internal", message: "Something went wrong. Try again.")
        }
        return data
    }

    static func get<Answer: Decodable>(_ path: String, _ query: [String: String] = [:]) async throws -> Answer {
        try JSONDecoder().decode(Answer.self, from: await send("GET", path, query))
    }

    @discardableResult
    static func send(_ method: String, _ path: String, json: [String: Any]) async throws -> Data {
        try await send(method, path, body: JSONSerialization.data(withJSONObject: json))
    }

    static func ask<Answer: Decodable>(_ method: String, _ path: String, json: [String: Any] = [:]) async throws -> Answer {
        try JSONDecoder().decode(Answer.self, from: await send(method, path, json: json))
    }

    /// One line of JSON, a line break, and the rest.
    private static func parts(_ message: Data) throws -> ([String: Any], Data) {
        guard let end = message.firstIndex(of: 10),
              let head = try JSONSerialization.jsonObject(with: message[..<end]) as? [String: Any] else { throw CocoaError(.coderReadCorrupt) }
        return (head, Data(message[(end + 1)...]))
    }
}

private extension String {
    var escaped: String { addingPercentEncoding(withAllowedCharacters: .init(charactersIn: "a"..."z").union(.init(charactersIn: "A"..."Z")).union(.init(charactersIn: "0"..."9")).union(.init(charactersIn: "-._~"))) ?? "" }
}

extension Encodable {
    /// For the parts of a request, where the types are mixed.
    var json: Any { (try? JSONSerialization.jsonObject(with: JSONEncoder().encode(self))) ?? NSNull() }
}
