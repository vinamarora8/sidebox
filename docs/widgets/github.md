# GitHub

A button with how many GitHub notifications you have, as two badges: unread (red), and read but not done (yellow). A tap opens them in the browser.

## What it needs

GitHub's command line tool `gh` (`brew install gh`), logged in with `gh auth login`. The helper never sees your credentials.

The helper asks GitHub for the numbers once a minute, through `gh`.

## Settings

- **Show a badge for:** turns each of the two badges on or off. Both are on by default.
