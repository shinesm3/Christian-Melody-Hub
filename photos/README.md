# Photo submission folder

Place your own or rights-cleared photographs directly in this folder and list each one in `credits.csv`.

Required columns:
- `filename`: exact filename of the image in this folder
- `actress`: the actress shown in the photograph
- `credit`: photographer or rights holder to credit
- `rights_basis`: exactly one of `owned`, `written_permission`, or `licensed`
- `rights_reference`: a real supporting reference, such as your own-photo note, written permission date/reference, or licence and source URL

Do not add Google/Instagram downloads or film/promotional images unless you have permission or a licence covering Instagram reuse. A filled CSV row is a record, not legal proof; retain the actual permission/licence evidence yourself.

The daily workflow selects one actress with at least three unused eligible photos. It makes one 30-second vertical Reel using up to five images. Used image hashes are recorded in `folder_published.json` so the same file is not reused.

First run manually with `publish=false` and inspect the artifact. Scheduled runs are configured for direct publication after the folder and credentials are ready.
