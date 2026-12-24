import AVFoundation
import SwiftUI

/// How to get music here that is already on a computer.
struct ConnectView: View {
    @Environment(Prefs.self) private var prefs
    @Environment(Store.self) private var store
    @Environment(\.dismiss) private var dismiss
    @State private var scanning = false
    @State private var wrong = false

    var body: some View {
        ScrollView {
            VStack(spacing: 26) {
                Mark().frame(width: 104, height: 104).padding(.top, 48)
                VStack(spacing: 8) {
                    Text("Music from your computer").font(.title.bold())
                    Text("If you use SoloQ on Windows, your songs and playlists can be copied here. The iPhone works without it, too.")
                        .quiet()
                }
                .multilineTextAlignment(.center)
                VStack(alignment: .leading, spacing: 18) {
                    step(1, "Open SoloQ on your computer and go to Settings, iPhone.")
                    step(2, "Turn on “Copy music to an iPhone”. A code appears.")
                    step(3, "Scan it here. Both have to be on the same Wi-Fi.")
                }
                .padding(20)
                .background(prefs.theme.textColor.opacity(0.07), in: .rect(cornerRadius: 20, style: .continuous))
                Button { scanning = true } label: {
                    Label("Scan code", systemImage: "qrcode.viewfinder").font(.headline).frame(maxWidth: .infinity).padding(.vertical, 15)
                }
                .buttonStyle(PillStyle())
                PairPaste(wrong: $wrong)
            }
            .padding(.horizontal, 24).padding(.bottom, 24)
        }
        .backdrop(prefs.theme.accent)
        .sheet(isPresented: $scanning) { ScanView() }
        .wrongCode($wrong)
        .navigationBarTitleDisplayMode(.inline)
        .onChange(of: store.connection) { if store.connection != nil { dismiss() } } // Home shows how far it is
    }

    private func step(_ number: Int, _ text: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 14) {
            Text("\(number)").font(.headline).foregroundStyle(.tint).frame(width: 16)
            Text(text).fixedSize(horizontal: false, vertical: true)
        }
    }
}

/// For when the camera isn't an option: "Copy link" on the computer.
struct PairPaste: View {
    @Environment(Sync.self) private var sync
    @Binding var wrong: Bool

    var body: some View {
        HStack(spacing: 10) {
            Text("Or paste the link").quiet()
            PasteButton(payloadType: String.self) { texts in
                Task { @MainActor in wrong = !sync.pair(texts.first ?? "") }
            }
            .buttonBorderShape(.capsule).labelStyle(.titleAndIcon)
        }
        .font(.subheadline)
    }
}

extension View {
    func wrongCode(_ shown: Binding<Bool>) -> some View {
        alert("That isn't a SoloQ code", isPresented: shown) { Button("OK") {} } message: {
            Text("Use the code from Settings, iPhone in SoloQ on your computer.")
        }
    }
}

/// The logo, drawn like tools/make_icon.py draws it.
struct Mark: View {
    var body: some View {
        Canvas { canvas, size in
            let side = size.width, stroke = side * 0.11, radius = side * 0.3, middle = side * 0.485
            canvas.fill(Path(roundedRect: CGRect(origin: .zero, size: size), cornerRadius: side * 0.22, style: .continuous), with: .color(Color(hex: "#14110d")))
            let ring = CGRect(x: middle - radius, y: middle - radius, width: radius * 2, height: radius * 2).insetBy(dx: stroke / 2, dy: stroke / 2)
            canvas.stroke(Path(ellipseIn: ring), with: .color(Color(hex: "#f2b25c")), lineWidth: stroke)
            let centre = middle + (radius - stroke / 2) * 0.7071 + side * 0.028, reach = side * 0.118
            let tail = Path { $0.move(to: CGPoint(x: centre - reach, y: centre - reach)); $0.addLine(to: CGPoint(x: centre + reach, y: centre + reach)) }
            canvas.stroke(tail, with: .color(Color(hex: "#14110d")), lineWidth: stroke * 1.62)
            canvas.stroke(tail, with: .color(Color(hex: "#fbf3e6")), lineWidth: stroke)
        }
        .accessibilityHidden(true)
    }
}

struct ScanView: View {
    @Environment(Sync.self) private var sync
    @Environment(\.dismiss) private var dismiss
    @Environment(\.openURL) private var openURL
    @State private var allowed: Bool?
    @State private var other = false

    var body: some View {
        NavigationStack {
            ZStack {
                Color.black.ignoresSafeArea()
                if allowed == true {
                    Scanner { code in
                        if sync.pair(code) { dismiss() } else { other = true }
                    }
                    .ignoresSafeArea()
                    RoundedRectangle(cornerRadius: 28, style: .continuous).strokeBorder(.white.opacity(0.9), lineWidth: 3).frame(width: 250, height: 250)
                    VStack {
                        Spacer()
                        Text(other ? "That isn't a SoloQ code." : "Point at the code in SoloQ on your computer.")
                            .font(.subheadline.weight(.medium)).padding(.horizontal, 16).padding(.vertical, 10)
                            .background(.ultraThinMaterial, in: .capsule).padding(.bottom, 40)
                    }
                } else if allowed == false {
                    ContentUnavailableView {
                        Label("The camera isn't available", systemImage: "camera.fill")
                    } description: {
                        Text("Allow it in Settings, or scan the code with the Camera app and open the link.")
                    } actions: {
                        Button("Open Settings") { openURL(URL(string: UIApplication.openSettingsURLString)!) }
                    }
                }
            }
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } } }
        }
        .preferredColorScheme(.dark)
        .task { allowed = AVCaptureDevice.default(for: .video) == nil ? false : await AVCaptureDevice.requestAccess(for: .video) }
    }
}

/// The camera, looking for QR codes.
private struct Scanner: UIViewControllerRepresentable {
    let found: (String) -> Void

    func makeUIViewController(context: Context) -> Controller { Controller(found) }
    func updateUIViewController(_ controller: Controller, context: Context) {}

    final class Controller: UIViewController, AVCaptureMetadataOutputObjectsDelegate {
        private let session = AVCaptureSession()
        private let queue = DispatchQueue(label: "scanner")
        private let found: (String) -> Void
        private var picture: AVCaptureVideoPreviewLayer?
        private var last = ""

        init(_ found: @escaping (String) -> Void) {
            self.found = found
            super.init(nibName: nil, bundle: nil)
        }

        required init?(coder: NSCoder) { nil }

        override func viewDidLoad() {
            super.viewDidLoad()
            let output = AVCaptureMetadataOutput()
            guard let camera = AVCaptureDevice.default(for: .video), let input = try? AVCaptureDeviceInput(device: camera),
                  session.canAddInput(input), session.canAddOutput(output) else { return }
            session.addInput(input)
            session.addOutput(output)
            output.setMetadataObjectsDelegate(self, queue: .main)
            output.metadataObjectTypes = [.qr]
            let picture = AVCaptureVideoPreviewLayer(session: session)
            picture.videoGravity = .resizeAspectFill
            view.layer.addSublayer(picture)
            self.picture = picture
        }

        override func viewDidLayoutSubviews() {
            super.viewDidLayoutSubviews()
            picture?.frame = view.bounds
        }

        override func viewWillAppear(_ animated: Bool) {
            super.viewWillAppear(animated)
            queue.async { [session] in session.startRunning() }
        }

        override func viewDidDisappear(_ animated: Bool) {
            super.viewDidDisappear(animated)
            queue.async { [session] in session.stopRunning() }
        }

        func metadataOutput(_ output: AVCaptureMetadataOutput, didOutput objects: [AVMetadataObject], from connection: AVCaptureConnection) {
            guard let text = (objects.first as? AVMetadataMachineReadableCodeObject)?.stringValue, text != last else { return }
            last = text
            found(text)
        }
    }
}
