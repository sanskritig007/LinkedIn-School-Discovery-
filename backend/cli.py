import argparse
import json
from pathlib import Path

from main import build_csv_bytes, run_discovery_pipeline
from schemas import SearchRequest


def main():
    parser = argparse.ArgumentParser(
        description="EDXSO LinkedIn School Influencer Discovery CLI"
    )
    parser.add_argument(
        "phrase",
        nargs="?",
        default="K12 B2B Sales",
        help='Search phrase (default: "K12 B2B Sales")',
    )
    parser.add_argument(
        "--mode",
        choices=["auto", "demo", "manual_urls"],
        default="auto",
        help="auto = Live APIs (default), demo = Offline labelled dataset, manual_urls = Pass --urls",
    )
    parser.add_argument(
        "--urls",
        nargs="*",
        default=[],
        help="Optional LinkedIn post URLs when using --mode manual_urls",
    )
    args = parser.parse_args()

    print(f'\nRunning EDXSO 6-Stage Pipeline for: "{args.phrase}" (mode={args.mode})...\n')
    request = SearchRequest(
        phrase=args.phrase,
        mode=args.mode,
        manual_post_urls=args.urls,
    )
    result = run_discovery_pipeline(request)

    # Print Stage 2 Posts
    print(f"=== STAGE 2: {len(result.posts)} DISCOVERED LINKEDIN POSTS ===")
    for i, post in enumerate(result.posts, start=1):
        print(f"  {i}. {post.author} ({post.date}) -> {post.post_url}")

    # Print Stage 5 Ranked Commenters
    print(f"\n=== STAGE 5: {result.total_unique_commenters} RANKED COMMENTERS ===")
    for rank, person in enumerate(result.ranked_commenters, start=1):
        tags = ", ".join(person.school_ecosystem_indicators) or "None"
        print(f"\n  #{rank} {person.name} — Score: {person.relevance_score}/100")
        print(f"     Role/Org   : {person.current_role} @ {person.organisation} ({person.location})")
        print(f"     Indicators : {tags}")
        print(f"     Why Match  : {person.explanation}")
        print(f"     Profile    : {person.profile_url}")
        print(f"     Post Link  : {', '.join(person.commented_post_urls)}")

    # Stage 6: Save JSON & CSV in exports/
    exports_dir = Path(__file__).resolve().parent.parent / "exports"
    exports_dir.mkdir(exist_ok=True)
    safe_name = result.phrase.lower().replace(" ", "_")[:30] or "results"

    json_path = exports_dir / f"edxso_{safe_name}.json"
    csv_path = exports_dir / f"edxso_{safe_name}.csv"

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(result.model_dump(), f, indent=2, ensure_ascii=False)

    with open(csv_path, "wb") as f:
        f.write(build_csv_bytes(result).getvalue())

    print("\n=== STAGE 6: EXPORTS SAVED ===")
    print(f"  JSON : {json_path}")
    print(f"  CSV  : {csv_path}\n")


if __name__ == "__main__":
    main()
