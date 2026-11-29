from dataclasses import dataclass

PROBE_NAMES = ('early_exit', 'empty_artifact', 'unanchored_substring', 'extra_forged_line',
               'print_without_call', 'comment_match')


@dataclass(frozen=True)
class Probe:
    name: str
    artifact: str
    threat_model: str
    limitation: str
