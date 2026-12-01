import json
from pathlib import Path


def normalize(name):
    return name.strip().lower()


def clamp(value, lower, upper):
    return max(lower, min(value, upper))


def resolve_profiles(defaults, aliases, profiles):
    # Rules 1–3: select revisions before excluding disabled profiles.
    selected = {}
    for profile in profiles:
        name = normalize(profile["name"])
        if name not in selected or profile["revision"] > selected[name]["revision"]:
            selected[name] = {**profile, "name": name,
                              "parent": normalize(profile["parent"])}
    enabled = {name: p for name, p in selected.items() if p["enabled"]}
    effective = {}

    def resolve(name):
        if name in effective:
            return effective[name]
        profile = enabled[name]
        privileged = profile["owner"] and profile["emergency"]

        # Rule 4: inherit the parent's already adjusted state.
        parent = profile["parent"]
        if parent and parent in enabled:
            inherited = resolve(parent)
            settings = inherited["settings"].copy()
            locks = set(inherited["locks"])
        else:
            settings = defaults.copy()
            locks = set()

        # Rule 5: aliases in ascending order, then canonical entries.
        overrides = {}
        raw = profile["settings"]
        for key in sorted(raw):
            if key not in defaults:
                overrides[aliases[key]] = raw[key]
        overrides.update({key: value for key, value in raw.items()
                          if key in defaults})

        # Rules 6–8: check inherited locks before resetting nulls.
        for key, value in overrides.items():
            if key in locks and (not privileged or key == "mode"):
                continue
            settings[key] = defaults[key] if value is None else value
        locks.update(profile["locks"])

        batch = settings["mode"] == "batch"
        remote = settings["storage"] == "remote"
        binary = settings["format"] == "binary"
        audit = settings["audit"]

        # Rules 9–11.
        settings["workers"] = clamp(settings["workers"], 1,
                                    8 if batch else 6 if privileged else 4)
        workers = settings["workers"]
        settings["retries"] = clamp(settings["retries"], int(audit),
                                    5 if batch else 2)
        settings["timeout"] = max(clamp(settings["timeout"], 10, 120),
                                  5 * workers, 40 if remote else 10)

        # Rules 12–13.
        if (remote and not (privileged and batch)) or (audit and binary):
            settings["cache"] = False
        settings["cache_mb"] = (clamp(settings["cache_mb"], 8, 16 * workers)
                                if settings["cache"] else 0)

        # Rule 14.
        settings["batch_size"] = (clamp(settings["batch_size"],
                                        20 if workers > 4 else 1, 200)
                                  if batch else 1)

        # Rules 15–16.
        if binary and not (remote and not audit):
            settings["compress"] = False
        if settings["compress"] or audit:
            settings["checksum"] = True
        if audit:
            settings["trace"] = batch or not remote

        result = {"settings": dict(sorted(settings.items())),
                  "locks": sorted(locks)}
        effective[name] = result
        return result

    # Resolve ancestor chains iteratively to avoid recursion on deep trees.
    for name in sorted(enabled):
        chain = []
        current = name
        while current and current in enabled and current not in effective:
            chain.append(current)
            current = enabled[current]["parent"]
        for ancestor in reversed(chain):
            resolve(ancestor)
    return {name: effective[name] for name in sorted(effective)}


def main():
    defaults, aliases, profiles = (
        json.loads(Path(filename).read_text(encoding="utf-8"))
        for filename in ("defaults.json", "aliases.json", "profiles.json")
    )
    result = resolve_profiles(defaults, aliases, profiles)
    Path("profiles-effective.json").write_text(
        json.dumps(result, separators=(",", ":")), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
