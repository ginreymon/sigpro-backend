from rest_framework import status

from apps.stamping.repositories.op_stamping_repository import OPStampingRepository
from core.exceptions import error_response


def order_unavailable_response(doc_type, doc_number):
    """404 for an OP lookup that returned nothing, telling apart an OP that does not exist in the ERP
    (`order_not_found`) from one that exists but its ERP state is filtered out (`order_status_not_allowed`).
    A failure of the lookup itself is not caught here: it surfaces as a server error, never as "not found"."""
    erp_status = OPStampingRepository.get_estado_op(doc_type, int(doc_number))
    extra = {"op_type": doc_type, "op_number": int(doc_number), "erp_status": erp_status}
    if erp_status is None:
        message = "The production order does not exist in the ERP."
        code = "order_not_found"
    else:
        message = "The production order exists but its ERP state is not allowed."
        code = "order_status_not_allowed"
    return error_response(
        message, status_code=status.HTTP_404_NOT_FOUND, code=code, legacy={"error": message}, extra=extra,
    )
