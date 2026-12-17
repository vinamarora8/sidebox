# Slack

A button that opens Slack, in the workspace that you choose for it. There can be a button for each workspace. It isn't in the default layout: drag it onto the screen in the Mac app, then click it to choose one of the workspaces that you're signed in to.

The badge is how many mentions and direct messages are unread in that workspace. On a button without a workspace it counts all of them, like Slack's icon in the Dock.

A button with a workspace shows that one's icon with a small Slack logo on it, or just Slack's logo if the helper can't download it. After the helper starts, it can take a few seconds until the icon is there.

## What it needs

The Slack desktop app, signed in to your workspaces. The helper gets the list of workspaces, the numbers and the links to the icons from a file that the Slack app keeps for itself, so there's no other login.

That file isn't documented, so an update of Slack can break this: the menu then has no workspaces, or the buttons have no badges or icons, and the helper's log says why. The buttons still open the ones they are set to.

## Settings

| In the Mac app | In the [layout file](../../docs/protocol.md#layout) | Default | What it does |
|---|---|---|---|
| **Workspace** | `workspace` | None ("All workspaces") | The workspace that the badge counts and a tap opens, by its id: a `T`, then capital letters and digits, e.g. `"T0123ABCD"`. Without it, the badge counts all workspaces, and a tap just brings Slack to the front, with whichever workspace is open there. If it isn't an id, a tap does the same, but there's no badge |
| **Icon** | `image` | None | An image of your own, which takes the place of the workspace's icon or Slack's logo, by its name in `images/`, next to the layout file. If it can't be shown, the button looks like it would without it |

- To find a workspace's id, open the workspace in the browser: it's the part of the address that starts with a `T` (`app.slack.com/client/T0123ABCD/...`).
- The Mac app keeps a small copy of your image in that folder (`~/Library/Application Support/sidebox/images`), and never deletes one.

## Protocol

This part is for working on the code. What the files in this folder are for is in [`widgets/README.md`](../README.md), and what all features share in [`docs/protocol.md`](../../docs/protocol.md).

### Widgets

| `type` | `w` x `h` |
|---|---|
| `slack` | 112x112 |

### Actions

| Action | Params | Effect |
|---|---|---|
| `slack.open` | | Open Slack, in the workspace from the button's [settings](#settings) |

### Topics

#### `slack.unread`

The number for the badge. Each Slack button gets its own, on every change of what it should show.

```json
{"topic": "slack.unread", "widget": "slack-2", "count": 2}
```

- `widget`: the name of the button.
- `count`: how many are unread in the workspace from the button's [settings](#settings). Without one, in all workspaces that you're signed in to.
- It's `null` when the Mac doesn't know: Slack isn't running, the button's workspace isn't one that you're signed in to, or the helper can't find the numbers. The board shows no badge then, like for 0.

The helper looks every second if Slack's file changed.

#### `slack.icon` (BLOB)

The icon of a Slack button's workspace or your own image for it, which the button shows instead of Slack's logo. Each Slack button gets its own, whenever it should show another one.

```json
{"topic": "slack.icon", "widget": "slack-2", "w": 68, "h": 68, "format": "rgb565a8"}
```

- `widget`: the name of the button.
- Data: `w*h` RGB565 pixels as in [`spotify.art`](../player/README.md#spotifyart-blob), then `w*h` bytes with the alpha of each (0 is see-through), at the size that Slack has its icons in. They are square: the board rounds the corners.
- It has the small Slack logo in the bottom left corner already, with a see-through gap around it. [`host/sidebox_host/artwork.py`](../../host/sidebox_host/artwork.py) has the numbers for that from [`design.css`](design.css), and `slack_mark.png` next to it is `SLACK_LOGO` from [`design.js`](design.js) at 26px.

As a JSON message, without an image, it says that there's none. The button then shows Slack's logo:

```json
{"topic": "slack.icon", "widget": "slack"}
```

That's for a button without an image of your own, and without a workspace in its [settings](#settings), and when the Mac doesn't have the icon: it's still downloading, it couldn't (offline, the icon is gone, ...), or the workspace isn't one that you're signed in to.

The helper ([`icons.py`](icons.py)) only follows links to the two servers that Slack has its icons on, downloads the icon of every workspace once if there's a Slack button, and keeps them until it restarts. The Mac app gets them too (`choices` in [`configurator/README.md`](../../configurator/README.md#the-connection-to-the-mac)). If that fails, it tries again every minute.
