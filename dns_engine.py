import logging
import ipaddress
# Add RR, A, CNAME, TTL to imports
from dnslib import DNSRecord, RCODE, RR, A, CNAME, QTYPE 
from dnslib.server import BaseResolver, DNSServer, DNSLogger
import config

class FirewallResolver(BaseResolver):
    def __init__(self, storage):
        self.storage = storage

    def is_valid_ip(self, text):
        try:
            ipaddress.ip_address(text)
            return True
        except ValueError:
            return False

    def resolve(self, request, handler):
        qname = str(request.q.qname)
        reply = request.reply()
        
        # 0. Check Redirections (Always Active)
        stripped_qname = qname.rstrip('.')
        redirect_target = None
        with self.storage.lock:
            redirect_target = self.storage.redirections.get(stripped_qname)
            current_mode = self.storage.mode # Capture thread-safe copy
            
        if redirect_target:
            reply.header.rcode = RCODE.NOERROR
            if self.is_valid_ip(redirect_target):
                reply.add_answer(RR(qname, QTYPE.A, rdata=A(redirect_target), ttl=60))
            else:
                reply.add_answer(RR(qname, QTYPE.CNAME, rdata=CNAME(redirect_target), ttl=60))
            return reply

        # --- MODE LOGIC ---

        # 1. RECORD MODE (Allow All + Log)
        if current_mode == config.MODE_RECORD:
            self.storage.add_record(qname)
            return self.forward_query(request)

        # 2. RECORD_BL MODE (Allow All EXCEPT Blocked + Log)
        if current_mode == config.MODE_RECORD_BL:
            self.storage.add_record(qname)
            status = self.storage.check_status(qname)
            if status == 'BLOCK':
                reply.header.rcode = RCODE.NXDOMAIN
                return reply
            return self.forward_query(request)

        # 3. DEFAULT MODE (Default Deny)
        # (Standard Logic)
        status = self.storage.check_status(qname)

        if status == 'ALLOW':
            return self.forward_query(request)
        
        if status == 'BLOCK':
            reply.header.rcode = RCODE.NXDOMAIN
            return reply

        self.storage.add_pending(qname)
        reply.header.rcode = RCODE.NXDOMAIN
        return reply

    def forward_query(self, request):
        try:
            proxy_r = request.send(
                config.UPSTREAM_DNS[0], 
                config.UPSTREAM_DNS[1], 
                timeout=config.UPSTREAM_TIMEOUT
            )
            return DNSRecord.parse(proxy_r)
        except Exception:
            reply = request.reply()
            reply.header.rcode = RCODE.SERVFAIL
            return reply

def start_dns_server(storage):
    file_log = logging.getLogger("dnslib")
    dns_logger = DNSLogger(logf=file_log.info, prefix=False)
    resolver = FirewallResolver(storage)
    server = DNSServer(
        resolver, 
        port=config.LISTEN_PORT, 
        address=config.LISTEN_ADDR,
        logger=dns_logger
    )
    return server