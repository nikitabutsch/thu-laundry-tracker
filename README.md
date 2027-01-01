# Tsinghua Dorm Laundry Tracker

Automated collector for washing machine and dryer availability across all **28 main-campus Tsinghua University dorm buildings** on the Haile (`海乐生活`) platform (`https://yshz-user.haier-ioc.com`), scheduled via GitHub Actions every ~10 minutes.

Built with **zero third-party dependencies** (Python 3.10+ stdlib only) and normalized CSV output ready for demand heatmaps and cross-dorm generalization modeling.

## Collected Scope

- **Discovery**: Dynamically queries `POST /position/nearPosition` around `(lng=116.3257, lat=40.0103)` and keeps `organizationId == 146`, excluding `position_id=497` (`200号`, Changping campus). Falls back to the 28-building static list if discovery transiently fails.
- **Categories**: `00` (`washer`) and `02` (`dryer`).
- **Dorm groups**:
  - `zijing` (10 buildings: Zijing 4, 5, 6, 15, 16, 17, 18, 19, 21, 23)
  - `nanqu` (13 South Area buildings)
  - `other_thu` (5 buildings: 双清北楼, 红杉学生公寓, 新斋, 清智公寓, 学生公寓32号楼)

## Data Schema

All timestamps use Beijing Time (`Asia/Shanghai`, ISO 8601 `+08:00`).

| File | Columns | Description |
|---|---|---|
| `data/metadata/buildings.csv` | `position_id,shop_id,name,group,categories,work_time,address` | Building catalog (sorted, deterministic upsert) |
| `data/metadata/devices.csv` | `device_id,position_id,category,name,floor` | Device catalog (sorted, deterministic upsert) |
| `data/daily/YYYY-MM-DD.csv` | `ts_bjt,position_id,category,device_id,floor,state,finish_time` | Per-device status snapshot (`1`=idle, `2`=busy, `3`=fault) |
| `data/summary.csv` | `ts_bjt,position_id,category,total,idle,busy,fault` | Aggregated counts per `(building, category)` per snapshot |

## Local Usage

```bash
# Run one snapshot across all 28 buildings
python3 collect.py

# Summarize availability (default: Zijing 21 dryers)
python3 analyze.py

# Inspect another building/category and export a heatmap PNG (if matplotlib is installed)
python3 analyze.py --building 39832 --category dryer --heatmap zijing21_dryers.png
python3 analyze.py --building 39832 --category washer
```

## Deploy to GitHub Actions (Zero Server)

```bash
cd /Users/nikitabutsch/.gemini/antigravity/scratch/thu-laundry-tracker
gh repo create thu-laundry-tracker --public --source=. --remote=origin --push
```

Or create an empty **Public** repo named `thu-laundry-tracker` on GitHub and push:

```bash
git remote add origin https://github.com/<your-username>/thu-laundry-tracker.git
git push -u origin main
```

### Important GitHub Actions Notes

1. **Use a Public repository** so 10-minute polling (`*/10 * * * *`, ~4,320 billable min/month due to per-minute rounding) is **100% free and unlimited**. Private repositories have a 2,000 free min/month limit.
2. **60-day inactivity pause**: GitHub automatically disables scheduled workflows after 60 days without manual repository activity. Clicking **Run workflow** once or pushing a small commit resets the timer.
3. **Cron jitter**: GitHub Actions schedules typically drift by ~5–15 minutes under load, which is ideal for modeling hourly/weekly usage patterns.
