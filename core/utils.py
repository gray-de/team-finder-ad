from django.core.paginator import Paginator

from .constants import FIRST_PAGE, PAGE_SIZE


def paginate_queryset(request, queryset):
    return Paginator(queryset, PAGE_SIZE).get_page(request.GET.get("page", FIRST_PAGE))


def paginate_context(request, queryset, name):
    page = paginate_queryset(request, queryset)
    query = request.GET.copy()
    query.pop("page", None)
    return {
        name: page,
        "page_obj": page,
        "query_prefix": query.urlencode() + "&" if query else "",
    }
