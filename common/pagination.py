
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class CustomPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 50

    def get_paginated_response(self, data):
        message = getattr(self, "message", "Data fetched successfully.")
        extra = getattr(self, "extra_data", {})

        response_data = {
            "message": message,
            "count": self.page.paginator.count,
            "next": self.get_next_link(),
            "previous": self.get_previous_link(),

            # ✅ both keys
            "results": data,
            "data": data,
        }

        response_data.update(extra)
        return Response(response_data)