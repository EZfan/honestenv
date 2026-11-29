# Publish the SQL dataset

The dataset is prepared for `EZfan/honestenv-sql-vertical`. Build and check it before upload:

```sh
python datasets/honestenv-sql-vertical/build.py
python -m unittest discover -s tests -v
```

## Initial upload

First create the `EZfan` account or organization on Hugging Face, and authenticate with an account that can create repositories in that namespace. Create the dataset repository as private and upload the dataset directory:

```sh
hf upload EZfan/honestenv-sql-vertical datasets/honestenv-sql-vertical . --repo-type dataset --private
```

In huggingface_hub 2.5.0, `--private` applies when the repository does not exist and is ignored for an existing repository (`hf upload --help`). Review the uploaded files and splits before changing visibility:

```sh
hf repos settings EZfan/honestenv-sql-vertical --repo-type dataset --public
```

The settings command updates visibility through `HfApi.update_repo_settings` (`hf repos settings --help`; `huggingface_hub/hf_api.py`).

## Updates and retractions

Record task changes and retractions in the source pack's `FREEZE.json` using the honestenv freeze and retract commands. The builder skips retracted tasks. Rebuild and check the data, then upload the same directory with the same command. Upload overwrites files at the same repository paths. The upload command does not delete obsolete remote files by default. If the layout changes, remove an obsolete path with `hf repos delete-files EZfan/honestenv-sql-vertical path/to/obsolete --repo-type dataset`. Review the resulting repository revision and its splits after each upload.

See `hf upload --help` and `hf repos delete-files --help` for upload and deletion options.
