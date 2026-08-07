import time
import logging
logger = logging.getLogger("worker")
logging.basicConfig(level=logging.INFO)
logger.info("MTS TenderPro Worker — DEVELOPMENT PROVIDER mode")
logger.info("Queue: Redis at REDIS_URL, watching jobs: OCR, document processing, AI extraction, price search, notifications")
logger.info("Phase 1: worker is idle — background jobs will be implemented in Phase 3 (OCR pipeline). Polling...")

# Placeholder worker loop — Phase 3 will replace with real Redis queue (arq/celery) consuming jobs
try:
    while True:
        time.sleep(30)
        logger.info("worker heartbeat — no jobs pending (Phase 1 idle)")
except KeyboardInterrupt:
    logger.info("worker shutdown")
