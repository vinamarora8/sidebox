<!-- Not claude.md: macOS ignores case in file names, so agents would read that as a CLAUDE.md -->

# Claude usage

How much of your Claude plan is left, with a bar for each limit: the session, the week, and the week for Fable. The white mark on a bar is the pace: what would be left if you spread your usage evenly over the limit's window (5 hours for the session, 7 days for the others).

## What it needs

Claude Code 2.1.273 or newer, logged in with `/login`. The helper never sees your credentials.

The helper asks Claude Code for its `/usage` report every 5 minutes, which takes ~2 seconds and doesn't use up any of the plan.

## Settings

- **Show usage consumed:** shows how much of each limit you've used, instead of how much is left. The pace is then what you would have used. Off by default.
