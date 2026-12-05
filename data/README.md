# Data

| File | Source | Rows |
|---|---|---|
| `DOHMH_MenuStat_Historical_20261027.csv` | NYC DOHMH MenuStat, historical file (2017-2018, 96 chains) | 65,219 rows, 49 columns |
| `compendium_2024.csv` | 2024 Adult Compendium of Physical Activities, parsed from the PDF | 1,111 activities |
| `2024-adult-compendium.pdf` | The original Compendium PDF (lists 1,114 activities; 3 are not parsed yet) | - |

These two CSVs are loaded into the staging tables `stg_menustat` and `stg_compendium` in Supabase
(Table Editor -> Import data from CSV), then `05_etl.sql` cleans and loads the final tables.

Not included: the USDA FoodData Central branded foods archive (about 450 MB) was explored but is not used by the project.
