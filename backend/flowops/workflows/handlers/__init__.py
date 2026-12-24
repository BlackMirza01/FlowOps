from flowops.workflows.handlers import invoice, leads, nurture, orders, reporting, support

HANDLERS = {
    "invoice": invoice.run,
    "leads": leads.run,
    "nurture": nurture.run,
    "support": support.run,
    "orders": orders.run,
    "reporting": reporting.run,
}
