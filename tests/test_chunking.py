from app.services.chunking import chunk_pages, split_text
from app.services.extraction import PageText


def test_short_text_is_one_chunk():
    assert split_text("Hello world, this is short.", 1000, 100) == ["Hello world, this is short."]


def test_empty_text_gives_no_chunks():
    assert split_text("   \n\n  ", 1000, 100) == []


def test_chunks_respect_size_limit():
    text = " ".join(f"Sentence number {i} talks about refunds." for i in range(200))
    chunks = split_text(text, 300, 50)
    assert len(chunks) > 5
    assert all(len(c) <= 300 for c in chunks)


def test_overlap_repeats_words_between_neighbours():
    text = " ".join(f"word{i}" for i in range(400))
    chunks = split_text(text, 200, 60)
    assert len(chunks) > 2
    first_tail = chunks[0].split()[-1]
    assert first_tail in chunks[1]


def test_no_content_is_lost():
    words = [f"w{i}" for i in range(500)]
    chunks = split_text(" ".join(words), 200, 40)
    joined = " ".join(chunks)
    assert all(w in joined for w in words)


def test_very_long_word_is_hard_split():
    chunks = split_text("x" * 2500, 1000, 100)
    assert all(len(c) <= 1000 for c in chunks)
    assert sum(len(c) for c in chunks) >= 2500


def test_arabic_text_is_chunked():
    text = " ".join("هذه جملة عن سياسة الاسترجاع في الشركة." for _ in range(60))
    chunks = split_text(text, 300, 50)
    assert len(chunks) > 1
    assert all(len(c) <= 300 for c in chunks)


def test_pages_keep_page_numbers_and_global_index():
    pages = [
        PageText(page=1, text="A" * 60 + " first page content here."),
        PageText(page=2, text="B" * 60 + " second page content here."),
    ]
    chunks = chunk_pages(pages, 1000, 100)
    assert [c.page for c in chunks] == [1, 2]
    assert [c.index for c in chunks] == [0, 1]


def test_tiny_fragments_are_dropped():
    pages = [PageText(page=1, text="12"), PageText(page=2, text="A real paragraph with enough text.")]
    chunks = chunk_pages(pages, 1000, 100)
    assert len(chunks) == 1 and chunks[0].page == 2
