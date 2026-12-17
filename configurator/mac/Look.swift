import AppKit

/// What the page can't know by itself about the window that it's drawn in. What each of these is for is
/// in ../README.md ("The connection to the Mac").
struct Look: Encodable, Equatable {
    var titleBar = 0.0
    // How wide the sidebars are, with the gap around the left one. The title bar keeps its title and its
    // buttons off them
    let left = 240.0
    let right = 232.0
    var active = false
    var colors = Colors()

    /// The system's colors, as they are right now. With Increase Contrast, macOS gives stronger ones
    /// by itself.
    struct Colors: Encodable, Equatable {
        let window = css([.windowBackgroundColor])
        let separator = css([.separatorColor])
        let accent = css([.controlAccentColor])  // WebKit would say that it's always the same blue
        // Stronger in dark mode, to set it apart from the widgets' previews, which are dark too
        let sidebar = css(
            [.windowBackgroundColor, .quaternarySystemFill],
            dark: [.windowBackgroundColor, .secondarySystemFill])
        let sidebarInactive = css([.windowBackgroundColor, .tertiarySystemFill])
    }
}

/// Colors on top of each other, the first one at the bottom. Both for light and for dark mode, so that
/// the page never has to wait for the other one.
private func css(_ light: [NSColor], dark: [NSColor]? = nil) -> String {
    "light-dark(\(mix(light, .aqua)), \(mix(dark ?? light, .darkAqua)))"
}

private func mix(_ layers: [NSColor], _ appearance: NSAppearance.Name) -> String {
    var layers: [NSColor] = layers
    NSAppearance(named: appearance)!.performAsCurrentDrawingAppearance {
        layers = layers.map { $0.usingColorSpace(.sRGB)! }  // now they are fixed
    }
    // Not with blended(), which does it in another color space
    let channels = [\NSColor.redComponent, \.greenComponent, \.blueComponent].map { channel in
        let mixed = layers.dropFirst().reduce(layers[0][keyPath: channel]) {
            $0 + ($1[keyPath: channel] - $0) * $1.alphaComponent
        }
        return String(Int((mixed * 255).rounded()))
    }
    return "rgb(\(channels.joined(separator: " ")) / \(layers[0].alphaComponent))"
}
