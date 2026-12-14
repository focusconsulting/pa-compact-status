# PA Compact Delivery Status

A static snapshot of delivery status for the PA Compact Licensing Platform MVP: scope, progress, critical path, recent work and risks.

Published with GitHub Pages from `index.html`. The numbers come from Jira and GitHub at the time of export; each page shows its snapshot date.

## Daily refresh

`.github/workflows/daily.yml` rebuilds `index.html` every day at 6 am New York time from Jira and GitHub, and can also be run by hand from the Actions tab.

- `scripts/build.py` fetches the work items and recent merges and writes `index.html`.
- `template/static.html` holds the hand-written parts: vision, risks and the code link. Edit those there. It also keeps a "Since our last meeting" section as notes for the monthly executive deck; that section is not published on the page.
- The workflow needs two repository secrets: `JIRA_EMAIL` (the Atlassian account the token belongs to) and `JIRA_API_TOKEN`.
