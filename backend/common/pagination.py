from django.core.paginator import EmptyPage, Paginator
from django.db.models import QuerySet


def paginate_queryset(queryset: QuerySet, page: int = 1, page_size: int = 20) -> dict:
    safe_page = max(1, int(page or 1))
    safe_size = min(100, max(1, int(page_size or 20)))

    paginator = Paginator(queryset, safe_size)
    try:
        page_obj = paginator.page(safe_page)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages) if paginator.num_pages > 0 else []

    items = list(page_obj.object_list) if hasattr(page_obj, "object_list") else []
    return {
        "items": items,
        "meta": {
            "total_items": paginator.count,
            "total_pages": paginator.num_pages,
            "page": safe_page if paginator.num_pages == 0 else page_obj.number,
            "page_size": safe_size,
            "has_next": page_obj.has_next() if hasattr(page_obj, "has_next") else False,
            "has_previous": page_obj.has_previous() if hasattr(page_obj, "has_previous") else False,
        },
    }
