# Data checksums

Every bundled outbreak file is rebuilt from its original source by `scripts/build_datasets.py` and
`scripts/build_linelists.py`, which download the source and record its SHA-256. On 27 December 2026
all eleven files were rebuilt from freshly downloaded sources: each source still had the checksum
recorded here, and each rebuilt file was identical, byte for byte, to the one in the repository. On
28 December 2026 four more were added (dengue on Yap and Fais, Zika in Girardot and San Andres), and
the rebuild left the first eleven unchanged.
`src/epiloom/data/files/SHA256SUMS` holds the files' own checksums, and a test checks them.

This shows the files match their sources, not that the sources match the printed papers. The
sources are the `outbreaks` R package (reconverse), Tomás Aragón's copy of the CDC Oswego case
study, and the Johns Hopkins CSSE archive; nobody here has compared their counts with the papers
they cite.

| File | SHA-256 of the file | Source | SHA-256 of the source |
| --- | --- | --- | --- |
| flu_school_1978.csv | `7c114fa1f1efa7a5f377d44bca0d7847d95f54603ef9c3d84b000eea0011692d` | https://raw.githubusercontent.com/reconverse/outbreaks/master/data/influenza_england_1978_school.RData | `395f577bb82f1d93e3a43cfbf6a23330316e80b26bba4b61e7f15fd1cca1f7b2` |
| measles_hagelloch_1861.csv | `1e2fe4727eac5d7b11acf057d5731f11f296dbc2a94563574dd3c217920f6e52` | https://raw.githubusercontent.com/reconverse/outbreaks/master/data/measles_hagelloch_1861.RData | `96bee14f621ce18c490e0c4c9f8b6c00c6f3e55c31105e3bcb868adddebaee04` |
| ebola_kikwit_1995.csv | `678f3d9c922b162ab11f50265591f5c76da8defa23dead48e70e9709e0209017` | https://raw.githubusercontent.com/reconverse/outbreaks/master/data/ebola_kikwit_1995.RData | `b440568471d9b31266645ba918b6d1f551c957bd603d9c93d236a6993f748b69` |
| ebola_sierra_leone_2014.csv | `cdf2497f3d979db08461a88373e6d466143f0a3a52f3238d381eecddbeb48871` | https://raw.githubusercontent.com/reconverse/outbreaks/master/data/ebola_sierraleone_2014.RData | `65e0f7073c8fe3b49ba7bf08a343af984f49ea1e4a7371ecc5a997e3b8a31f34` |
| zika_yap_2007.csv | `d8dbb823ab5b763c6a6276076372296aec0c02e1bf5897458f29497eeead4c70` | https://raw.githubusercontent.com/reconverse/outbreaks/master/data/zika_yap_2007.RData | `5c3e42b14405f72f5b82eec63f382fa805ad4bc7cb1dfb08b0248fff91be4f21` |
| sars_canada_2003.csv | `3ad265fcd47b614dce20ea1eb92463fdce61e3c7d67474c30c22879b7059645b` | https://raw.githubusercontent.com/reconverse/outbreaks/master/data/sars_canada_2003.RData | `ce066aaa024b58a61391094a458eb33911270203da342daccbd0ee485b2ce74b` |
| linelist_oswego_1940.csv | `4f2fe45ac6bada3e4e5057f8c3f2e650a8be5291b383ebc4cbbc6e47d1b92022` | https://raw.githubusercontent.com/taragonmd/data/2c0f56768a502ec753b6322a75cdcde78a92f1c6/oswego.txt | `19efec461d8c96d3fc224eef7914171c9873af0f5e9c43366c9b78c5cb546542` |
| linelist_hagelloch_1861.csv | `14d5b67bebb6478545060e7fa35f19c0dcf848b338a5e7c3b2484dc8f5bc5e85` | https://raw.githubusercontent.com/reconverse/outbreaks/master/data/measles_hagelloch_1861.RData | `96bee14f621ce18c490e0c4c9f8b6c00c6f3e55c31105e3bcb868adddebaee04` |
| linelist_mers_korea_2015.csv | `20971abf3b41adbc98481238d0984559c76656ecd62be98c69d4df790c8b533b` | https://raw.githubusercontent.com/reconverse/outbreaks/master/data/mers_korea_2015.RData | `2a08976a01d41ca6c4e800684c3606813dcadbac6e633483ef513b3f9f182b88` |
| linelist_h7n9_china_2013.csv | `0026d16b287835ce7a197304c52dd78fe34827a409db2d6d1551008ea9c33f7e` | https://raw.githubusercontent.com/reconverse/outbreaks/master/data/fluH7N9_china_2013.RData | `985b0bc7ab295cad644b0170562e9568b4e0469431e5ff5f4f88d30ceadcf6b1` |
| dengue_yap_2011.csv | `ec0646fe10daf44626dc06bb6e140e6adc4fc31e786e5cc848983828e87fa17e` | https://raw.githubusercontent.com/reconverse/outbreaks/master/data/dengue_yap_2011.RData | `f6a2a705e9c733f14a2ce4219aae8f879c47498e60e045f491017a0fdd2b0f7f` |
| dengue_fais_2011.csv | `2b553d5e816c5ac768843853fc8c0af5d775f4a0bc86f707d267fdc1e0417772` | https://raw.githubusercontent.com/reconverse/outbreaks/master/data/dengue_fais_2011.RData | `6db0eeeca041076004a8e27ff42d295c089172332981dbffb2bf89a5c432baa1` |
| zika_girardot_2015.csv | `3dd91323f4f8a70e89a1d49feb8917a75259ec511d51965a8feeee87b18c94d2` | https://raw.githubusercontent.com/reconverse/outbreaks/master/data/zika_girardot_2015.RData | `d6ecfbd418ec09155ebbce303053b7843456b890a25b3047e8d72514196d0122` |
| zika_sanandres_2015.csv | `e914a43b83f2f42c1fe978c23ec56fd989c3487ac3c90fe4a3297456895c03a9` | https://raw.githubusercontent.com/reconverse/outbreaks/master/data/zika_sanandres_2015.RData | `13069213d9e4acb30d6234371fbe01c93b9ec0c431aa303735f121b5fafc4663` |
| covid_weekly.csv | `6bdc0932f4eda0eff43844eb068ff961decbe43b66f163e78d2ceef721c201d6` | https://raw.githubusercontent.com/CSSEGISandData/COVID-19/master/csse_covid_19_data/csse_covid_19_time_series/time_series_covid19_confirmed_global.csv | `e6234a59eec4359d2577358b5220e1a7e3da74c162913cdb7d882db1413f98c2` |
