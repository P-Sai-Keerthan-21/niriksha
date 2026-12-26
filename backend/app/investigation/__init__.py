"""Cases, evidence, entities and findings.

models        what is stored, and the allowed status changes
access        who may work on which case
repositories  SQL, always inside an authorised case
audit         what is written to the audit log
service       the operations; the only module later API routes should call
"""
