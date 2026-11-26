import asyncio
import json
import os
from collections import Counter

import oracledb

from ingestion_pipeline.helpdesk_pipeline import (
    CLEANED,
    KB,
    ROOT,
    HelpdeskIngestionPipeline,
    read_sources,
)


EXPECTED_COUNTS = {
    "MS_WINDOWS_VPN_001": 8,
    "MS_WINDOWS_INSTALL_001": 3,
    "MS_STORE_APPS_001": 2,
    "MS_WORK_ACCOUNT_001": 3,
}


def connect_database():
    return oracledb.connect(
        user=os.environ["IAT_IT_USER"],
        password=os.environ["IAT_IT_PASSWORD"],
        dsn=os.environ["IAT_IT_DSN"],
    )


def check_destination():
    with connect_database() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT USER, SYS_CONTEXT('USERENV', 'CON_NAME')
                FROM dual
            """)
            user, container = cursor.fetchone()

            print("Connected user:", user)
            print("Container:", container)

            if user != "IT_SUPPORT_APP" or container != "FREEPDB1":
                raise RuntimeError(
                    "Use IT_SUPPORT_APP in FREEPDB1."
                )

            cursor.execute("""
                SELECT COUNT(*)
                FROM IT_SUPPORT_EMBEDDINGS
            """)
            rows = cursor.fetchone()[0]

            if rows:
                raise RuntimeError(
                    f"The destination already contains {rows} rows. "
                    "This initial-ingestion runner requires an empty "
                    "table. No existing data was changed."
                )


def decode_json(value):
    if hasattr(value, "read"):
        value = value.read()

    if isinstance(value, (str, bytes, bytearray)):
        value = json.loads(value)

    if not isinstance(value, dict):
        raise TypeError("Expected a JSON metadata object.")

    return value


def verify_ingestion(sources):
    source_map = {
        source["document_id"]: source
        for source in sources
    }

    counts = Counter()
    unique_chunks = set()
    total = 0

    with connect_database() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT text,
                       metadata,
                       VECTOR_DIMENSION_COUNT(embedding)
                FROM IT_SUPPORT_EMBEDDINGS
            """)

            for text, metadata, dimensions in cursor:
                if hasattr(text, "read"):
                    text = text.read()

                metadata = decode_json(metadata)
                document_id = metadata["document_id"]

                if dimensions != 1024:
                    raise RuntimeError("Stored vector dimension mismatch.")

                if not isinstance(text, str) or not text.strip():
                    raise RuntimeError("An empty text chunk was stored.")

                if document_id not in source_map:
                    raise RuntimeError("Unexpected document in the table.")

                source = source_map[document_id]
                page = metadata["page_number"]

                if page not in source["retained_pdf_pages"]:
                    raise RuntimeError("Invalid stored original page.")

                if (
                    metadata["source_reference"]
                    != source["source_reference"]
                ):
                    raise RuntimeError("Stored source reference mismatch.")

                key = (document_id, page, text)

                if key in unique_chunks:
                    raise RuntimeError("Duplicate document chunk found.")

                unique_chunks.add(key)
                counts[document_id] += 1
                total += 1

    if dict(counts) != EXPECTED_COUNTS:
        raise RuntimeError(
            "Stored chunk counts do not match the supplied corpus. "
            f"Actual counts: {dict(counts)}"
        )

    print("\nDatabase verification passed.")

    for document_id, count in EXPECTED_COUNTS.items():
        print(f"{document_id}: {counts[document_id]} chunks")

    print("Total stored chunks:", total)
    print("Vector dimensions: 1024")


async def main():
    os.chdir(ROOT)

    for name in (
        "IAT_IT_USER",
        "IAT_IT_PASSWORD",
        "IAT_IT_DSN",
    ):
        if not os.environ.get(name):
            raise RuntimeError(
                f"Missing environment variable: {name}"
            )

    sources = read_sources()

    if set(EXPECTED_COUNTS) != {
        source["document_id"]
        for source in sources
    }:
        raise RuntimeError(
            "The source register must contain the four supplied documents."
        )

    expected_files = {
        (KB / source["ingestion_file"]).resolve()
        for source in sources
    }
    actual_files = {
        path.resolve()
        for path in CLEANED.glob("*.json")
        if path.is_file()
    }

    if actual_files != expected_files:
        raise RuntimeError(
            "The cleaned folder does not match sources.json."
        )

    check_destination()

    toolkit = await (
        HelpdeskIngestionPipeline(
            config_path=ROOT / "ingestion_pipeline" / "ingestion_config.yaml"
        )
        .with_loader(source_name="reviewed_documents")
        .with_parser()
        .with_chunker()
        .with_indexer()
        .build()
    )

    print("\nStarting IAT ingestion...")

    # The SDK closes its resources after processing.
    await toolkit.process_documents_in_batches()

    print("\nIndexer statistics:", toolkit.indexer.stats)

    if toolkit.indexer.stats["failed_chunks"]:
        raise RuntimeError(
            "Some chunks failed indexing. Inspect the SDK logs."
        )

    verify_ingestion(sources)


if __name__ == "__main__":
    asyncio.run(main())