# Source terms and workflow permissions

Source register: `config/sources.csv` (access mode, public-display permission, check interval per source). Summary:

| Source | Use | Public display |
|---|---|---|
| UC Berkeley VROD + registry files | Automated download | Yes, CC BY 4.0 with citation |
| Verra Registry | Manual only, no automation | Link only |
| CARB joint auction results | Automated, 5s delay per robots.txt | Facts with citation |
| EEX EUA auction report | Manual, personal non-commercial use | No — never in Git or shared output |
| World Bank Carbon Pricing Dashboard | Manual download | Check file licence first |
| UNFCCC Article 6 pages | Manual, no automation (bot protection) | Official documents unchanged, with source |

## Workflow permissions
- Publishing: nothing is published without explicit approval of the exact version reviewed.
- Figures: every number in a post must match a source-reference list entry (`tools/check_post_figures.py`); independent figure-by-figure check before review.
- Accounts: automation acts only on the owner's own accounts; company-page posts are reposted and liked, never edited.
- Secrets: no credentials, tokens, or private data in this repository or in posts.
