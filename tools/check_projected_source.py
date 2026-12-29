"""Compare a submitted passive wheel to an independent local rebuild and Git source."""
import argparse
from pathlib import Path
import subprocess
import sys


CORE = "1d1dd2f4a8a3e9f28ada90943232cae03de122db"
ROOT = Path(__file__).resolve().parents[1]


def trusted_checkout(path, pin):
    # Only for operator-provisioned tool checkouts, never a submission.
    def git(*args):
        return subprocess.check_output(["git", "--no-replace-objects", "-C", str(path), *args],
                                       timeout=20, text=True).strip()

    if (git("rev-parse", "HEAD") != pin or git("rev-parse", "--show-prefix")
            or git("status", "--porcelain", "--untracked-files=all", "--ignored")):
        raise ValueError("Expected clean trusted checkout at " + pin)


def use_core(path):
    trusted_checkout(path, CORE)
    contracts = path / "contracts"
    families = ("module-publication", "publication-trust", "build-provenance",
                "release-ledger", "source-projection")
    sys.path[:0] = [str(ROOT), str(contracts / "source-projection/v0.2.0"),
                    str(contracts / "build-provenance/v0.2.0")] + [
        str(contracts / name / "v0.1.0") for name in families
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ("core", "store", "projection", "wheel", "rebuilt"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("repository", "commit", "module", "version", "recipe", "projection-sha256"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    try:
        use_core(args.core.resolve(strict=True))
        from author import read
        from proposal import MAX_ARTIFACT, encode_proposal
        from tools.projected_review import Selection, Submission, review_source

        if args.rebuilt.samefile(args.wheel):
            raise ValueError("Supply the independently rebuilt artifact separately")
        owner = Selection(args.store, args.repository, args.commit, args.module, args.version,
                          args.recipe, args.projection_sha256, args.rebuilt.name,
                          read(args.rebuilt, MAX_ARTIFACT))
        submission = Submission(read(args.projection), args.wheel.name, read(args.wheel, MAX_ARTIFACT))
        result = review_source(owner, submission)
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError) as exc:
        parser.exit(2, f"Source check stopped. {exc}\n")
    sys.stdout.buffer.write(encode_proposal(result))


if __name__ == "__main__":
    main()
