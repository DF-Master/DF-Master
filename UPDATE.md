# Update workflow

This repository keeps facts and presentation separate.

1. Edit `data/profile.yml`.
   - Keep publication `status` as `published`, `under_review`, or `preprint`.
   - Keep patent `status` as `granted` or `pending`.
   - Update `last_updated`.
2. Render every public file from that single source:

```bash
python3 scripts/render.py
```

The script rewrites `README.md`, `CV.md`, `assets/poster-light.svg`, and `assets/poster-dark.svg`. Running it twice with the same data leaves the files unchanged.

The same YAML file can be reused when refreshing the public pages on [jiangyida.top](https://jiangyida.top). Do not copy private phone numbers, birth dates, Gaokao rank, private repositories, or third-party resumes into this card.
