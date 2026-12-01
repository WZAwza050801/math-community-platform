"""Canonical web links to a discussion floor."""


def floor_path(topic_id: int, post_number: int) -> str:
    return f'/discussions/{topic_id}?postNumber={post_number}#post-{post_number}'
