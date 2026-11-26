import argparse
import asyncio

from retrieval_pipeline.helpdesk_retrieval import search_support_knowledge


async def main():
    parser = argparse.ArgumentParser(
        description="Test local IAT helpdesk retrieval."
    )
    parser.add_argument("question", help="The question to search for.")
    parser.add_argument(
        "--limit", type=int, default=2,
        help="Number of results, from 1 to 5.",
    )
    args = parser.parse_args()
    response = await search_support_knowledge(
        question=args.question, limit=args.limit,
    )
    print("\nQuestion:", args.question)
    print("Status:", response["status"])
    print("Results returned:", len(response["results"]))
    for number, result in enumerate(response["results"], start=1):
        print(f"\n--- Result {number} ---")
        print("Document:", result["document_title"])
        print("Document ID:", result["document_id"])
        print("Original PDF page:", result["original_page"])
        print("Product:", result["product"])
        print("Similarity:", round(result["similarity_score"], 4))
        print("Source:", result["source_reference"])
        print("Content:\n" + result["text"])


if __name__ == "__main__":
    asyncio.run(main())
