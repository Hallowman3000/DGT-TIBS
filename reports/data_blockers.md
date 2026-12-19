# Missing inputs and runtime

At the checkout root, `ls -l data/XAUUSD.csv data/XAUUSD.parquet` failed for both paths (No such file or directory). Only the request and three guides were supplied. There is no identified target broker, broker account specification, tick export, tester report or measured history quality. The book cited on Input Guide p. 1 was also absent. No external full text was used.

Provide one symbol per local file. Mandatory header and example (synthetic):

```csv
time_msc,seq,bid,ask
1736164800000,0,2599.95,2600.05
1736164800000,1,2599.95,2600.05
```

Use UTC Unix milliseconds and nonnegative integer ordinal in original feed order within each millisecond (both signed BIGINT), finite positive DOUBLE quotes with ask >= bid. Keep duplicate records with different ordinals. Use the same names/types for Parquet. Export at least 72 hours before each evaluation window, including session breaks. Verify symbol, timezone, coverage and contract externally. The offline file has no instrument metadata. Supply UTC session intervals and an account cost model separately. No real quotes were substituted.

`which wine metaeditor64 terminal64` returned no executables. A filesystem search found no MetaEditor or terminal64. Native compilation, MT5 parity, execution/error handling on a broker, calibration, holdout and all broker performance statistics remain pending. See README for the verification route.
