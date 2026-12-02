/*
 * libpcap 1.10 reports that an already-monitor-mode interface cannot set
 * rfmon. bettercap 2.31 treats that as a fatal error even when the interface
 * was put in monitor mode by the Nexmon driver.
 *
 * Nexmon's monitor interface is already in monitor mode, so report that the
 * operation is supported and make the actual rfmon ioctl a no-op.
 */
typedef struct pcap pcap_t;

int pcap_can_set_rfmon(pcap_t *p) {
    (void)p;
    return 1;
}

int pcap_set_rfmon(pcap_t *p, int monitor) {
    (void)p;
    (void)monitor;
    return 0;
}
