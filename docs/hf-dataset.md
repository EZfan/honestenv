# Publish the SQL dataset

The dataset is prepared for `EZfan/honestenv-sql-vertical`. Build and check it before upload:

```sh
python datasets/honestenv-sql-vertical/build.py
python -m unittest discover -s tests -v
```

## Initial upload

With an authenticated Hugging Face account that can create the repository, create it as private and upload the dataset directory:

```sh
hf upload EZfan/honestenv-sql-vertical datasets/honestenv-sql-vertical . --repo-type dataset --private
```

Source: `hf upload --help` in huggingface_hub 2.5.0. The help states that `--private` applies when the repository does not exist and is ignored for an existing repository. Review the uploaded files and splits before changing visibility:

```sh
hf repos settings EZfan/honestenv-sql-vertical --repo-type dataset --public
```

Source: `hf repos settings --help` in huggingface_hub 2.5.0. The singular `hf repo --help` is unavailable in this version. The CLI calls `HfApi.update_repo_settings` in `huggingface_hub/hf_api.py` to update visibility.

## Updates and retractions

Record task changes and retractions in the source pack's `FREEZE.json` using the honestenv freeze and retract commands. The builder skips retracted tasks. Rebuild and check the data, then upload the same directory with the same command. Upload overwrites files at the same repository paths. Remove obsolete remote files explicitly if the layout changes; the upload command does not delete them by default. Review the resulting repository revision and its splits after each upload.

Source: `hf upload --help` and the upload implementation in `huggingface_hub/cli/upload.py` and `huggingface_hub/hf_api.py`.
