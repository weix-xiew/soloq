import XCTest
@testable import SoloQ

final class ConnectionTests: XCTestCase {
    private let link = "soloq://pair?h=192.168.1.20,PC.local&p=48620&k=AAECAwQFBgcICQoLDA0ODw&n=PC"

    func testLink() throws {
        let connection = try XCTUnwrap(Connection(link: " \(link)\n"))
        XCTAssertEqual(connection.hosts, ["192.168.1.20", "PC.local"])
        XCTAssertEqual(connection.port, 48620)
        XCTAssertEqual(connection.name, "PC")
    }

    func testOtherCodesAreRefused() {
        for wrong in ["", "hello", "https://example.com", "soloq://pair", "soloq://pair?h=&p=1&k=AAECAwQFBgcICQoLDA0ODw", link.replacingOccurrences(of: "48620", with: "99999"), link.replacingOccurrences(of: "Dw", with: "")] {
            XCTAssertNil(Connection(link: wrong), wrong)
        }
    }

    /// The same example is in tests/test_api_phone.py, so that both sides keep agreeing.
    func testSignature() throws {
        let connection = try XCTUnwrap(Connection(link: link))
        XCTAssertEqual(connection.signature("POST", "/phone/changes?a=1", Data(#"{"x":1}"#.utf8)), "bab3a246a8bd044e950ef07455f6468e0db5207b8f7e7e8a718a26ddaa0b8c62")
    }

    func testChangesAreWrittenAsTheComputerReadsThem() throws {
        let changes = Changes(batch: "b", likes: [7: true], plays: [[7, 100]])
        let read = try XCTUnwrap(JSONSerialization.jsonObject(with: JSONEncoder().encode(changes)) as? NSDictionary)
        XCTAssertEqual(read, ["batch": "b", "likes": ["7": true], "plays": [[7, 100]]])
    }
}
