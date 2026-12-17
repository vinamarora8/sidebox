# Slack

A button that opens Slack, in the workspace that you choose for it. There can be a button for each workspace. It isn't in the default layout: drag it onto the screen in the Mac app, then click it to choose one of the workspaces that you're signed in to.

The badge is how many mentions and direct messages are unread in that workspace. On a button without a workspace it counts all of them, like Slack's icon in the Dock.

A button with a workspace shows that one's icon with a small Slack logo on it, or just Slack's logo if the helper can't download it. After the helper starts, it can take a few seconds until the icon is there.

## What it needs

The Slack desktop app, signed in to your workspaces. The helper gets the list of workspaces, the numbers and the links to the icons from a file that the Slack app keeps for itself, so there's no other login.

That file isn't documented, so an update of Slack can break this: the menu then has no workspaces, or the buttons have no badges or icons, and the helper's log says why. The buttons still open the ones they are set to.

## Settings

- **Workspace to open:** without one, the button opens whichever is open in Slack.
- **Icon:** an image of your own, which takes the place of the workspace's icon or Slack's logo. The Mac app keeps a small copy of it in `~/Library/Application Support/sidebox/images`, and never deletes one.

**By hand:** a workspace can also be set with its id, as `workspace` in [the layout file](../protocol.md#layout). To find the id, open the workspace in the browser: it's the part of the address that starts with a `T` (`app.slack.com/client/T0123ABCD/...`).

## How the icon gets its logo

The icon or your own image is a 68px image that the Mac sends, with the small Slack logo and the gap around it already in it. The board only rounds its corners. [`host/sidebox_host/artwork.py`](../../host/sidebox_host/artwork.py) has the numbers from `design/widgets/slack.css`, and `slack_mark.png` next to it is `SLACK_LOGO` from `design/widgets/slack.js` at 26px.
