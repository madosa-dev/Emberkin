/*
 * emberkinpatch.dylib - lets the native Mac client 1.14.2.42597 (arm64, no other) play on Emberkin's own server.
 * The changed copy of the client (app.py) loads it itself. nativeclient.py "start" hands it one file, named in the
 * environment variable EMBERKIN_CLIENT_START: a property list, 0600, deleted here as soon as it is read.
 *
 *   status    path: "ready" or the reason of a failure, as JSON, for the launcher
 *   log       path: what happened; names of settings only, never a value
 *   servers   "host:port" for the client's version and CDN requests, in numbers (127.0.0.1:9: nobody answers)
 *   hosts     the addresses the client may connect to, in numbers (127.0.0.1)
 *   options   what the client's launcher login reads as Battle.net's "Launch Options/WoW/..." (WEB_TOKEN in plain)
 *
 * In this order:
 *   1. Without that file, in any other build, or if one place to change is not found exactly once, the client ends
 *      with a message and an exit code (below). Until every change is in place it gets no connection at all.
 *   2. Its data is changed before any client code runs: keys and certificate bundle (Arctium's data, trusting the
 *      proxy's certificate), portal suffix, version and CDN addresses, telemetry host, and the name of Battle.net's
 *      settings, "net.battle".
 *   3. Its code is encrypted on disk and decrypts itself while starting. A thread waits for that, stops the other
 *      threads, finds the three places by pattern and changes them.
 *   4. For the whole run: Battle.net's settings, files and folders do not exist for the client. The only answers come
 *      from "options", WEB_TOKEN once. Connections and name lookups go to "hosts" only. No system proxy, no microphone.
 *
 * The client's own settings are kept by its bundle identifier; app.py gives the copy one of its own.
 *
 * Exit codes: 71 not started by Emberkin or a bad start file, 72 another client, 73 a place in the data, 74 a place in
 * the code, 75 the code was not decrypted in time.
 *
 * Derived from classicpatch.c of Classic-Launcher, Copyright (c) 2026 b4bass, MIT (LICENSE-Classic-Launcher.txt).
 * Keys, certificate bundle and patterns from the Arctium Launcher, Copyright (c) 2021-2023 Arctium, MIT
 * (LICENSE-Arctium.txt).
 */
#include <CommonCrypto/CommonCrypto.h>
#include <CoreFoundation/CoreFoundation.h>
#include <SystemConfiguration/SystemConfiguration.h>
#include <arpa/inet.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <libkern/OSCacheControl.h>
#include <mach-o/dyld.h>
#include <mach-o/loader.h>
#include <mach/mach.h>
#include <netdb.h>
#include <objc/message.h>
#include <objc/runtime.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include "arctium_data.h"

#if !defined(__arm64__)
#error "arm64 only"
#endif

enum { EXIT_START = 71, EXIT_CLIENT = 72, EXIT_DATA = 73, EXIT_CODE = 74, EXIT_DECRYPT = 75 };

#define BUILD "1.14.2.42597"
static const uint8_t CLIENT_UUID[16] = { 0xF0, 0x56, 0x90, 0xF7, 0xBB, 0x21, 0x3B, 0x7D, 0xBF, 0x14, 0x1B, 0x36, 0xAD, 0x9C, 0xD3, 0x00 };

#define BATTLENET "net.battle"
#ifndef OWN_DOMAIN                             /* (a test build uses a domain with made-up settings) */
#define OWN_DOMAIN "emberkin.b"                /* same length; no program uses it */
#endif
_Static_assert(sizeof OWN_DOMAIN == sizeof BATTLENET, "the name is replaced in place");

static intptr_t g_slide;
static uint8_t *g_text;                        /* the client's __text */
static uint64_t g_textAddr;                    /* the same, unslid */
static size_t g_textSize;
static uint8_t *g_copy;                        /* the copy the search runs on */
static uint8_t *g_dataLo, *g_dataHi;           /* __TEXT after __text */
static uint64_t g_sigSlot;                     /* unslid address of the signature modulus */
static double g_t0;
static atomic_int g_ready;                     /* every change is in place: connections are allowed */

/* from the start file */
static FILE *g_log;
static char g_status[1024];
static char g_servers[64] = "127.0.0.1:9";
static struct in_addr g_hosts[8];
static int g_nHosts;
static CFDictionaryRef g_options;
static CFDataRef g_token;                      /* WEB_TOKEN as the client expects it; given out once */

static double now(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + ts.tv_nsec / 1e9;
}

static void say(const char *fmt, ...) {
    char line[1024];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(line, sizeof line, fmt, ap);
    va_end(ap);
    fprintf(stderr, "[emberkinpatch %6.3fs] %s\n", now() - g_t0, line);
    if (g_log) { fprintf(g_log, "[%6.3fs] %s\n", now() - g_t0, line); fflush(g_log); }
}

/* text: our own words only, without anything that JSON would have to escape */
static void status(const char *state, int code, const char *text) {
    if (!*g_status) return;
    char tmp[sizeof g_status + 8];
    snprintf(tmp, sizeof tmp, "%s.new", g_status);
    int fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW | O_CLOEXEC, 0600);
    if (fd < 0) return;
    dprintf(fd, "{\"state\": \"%s\", \"pid\": %d, \"code\": %d, \"message\": \"%s\"}\n", state, getpid(), code, text);
    close(fd);
    rename(tmp, g_status);
}

__attribute__((noreturn)) static void fail(int code, const char *text) {
    say("ends with code %d: %s", code, text);
    status("failed", code, text);
    _exit(code);
}

/* ================================================================== the start file */
static int parse_host(const char *s, struct in_addr *a) { return inet_pton(AF_INET, s, a) == 1; }

static int text_of(CFTypeRef v, char *out, size_t n) {
    return v && CFGetTypeID(v) == CFStringGetTypeID() && CFStringGetCString(v, out, (CFIndex)n, kCFStringEncodingUTF8);
}

/* WEB_TOKEN as the client decrypts it (its function at 0x101f9734c): AES-128-CBC with PKCS7 padding and an IV of
 * zeros; key: PBKDF2-HMAC-SHA1, 1000 rounds, salt "someSalt", over these 16 bytes XOR the user's short name. */
extern CFStringRef NSUserName(void);
static CFDataRef encrypt_token(CFStringRef plain) {
    static const uint8_t entropy[16] = { 0xC8, 0x76, 0xF4, 0xAE, 0x4C, 0x95, 0x2E, 0xFE, 0xF2, 0xFA, 0x0F, 0x54, 0x19, 0xC0, 0x9C, 0x43 };
    uint8_t secret[16], key[16], out[1024 + 16];
    char user[256] = "", text[1024];
    size_t n = 0;
    if (!text_of(plain, text, sizeof text)) return NULL;
    CFStringGetCString(NSUserName(), user, sizeof user, kCFStringEncodingUTF8);
    size_t len = strlen(user);
    for (size_t i = 0; i < 16; i++) secret[i] = entropy[i] ^ (i < len ? (uint8_t)user[i] : 0);
    int ok = CCKeyDerivationPBKDF(kCCPBKDF2, (const char *)secret, 16, (const uint8_t *)"someSalt", 8, kCCPRFHmacAlgSHA1, 1000, key, 16) == 0
          && CCCrypt(kCCEncrypt, kCCAlgorithmAES, kCCOptionPKCS7Padding, key, 16, NULL, text, strlen(text), out, sizeof out, &n) == kCCSuccess;
    memset_s(text, sizeof text, 0, sizeof text);
    memset_s(key, sizeof key, 0, sizeof key);
    return ok ? CFDataCreate(NULL, out, (CFIndex)n) : NULL;
}

static CFDictionaryRef read_start_file(const char *path) {
    struct stat st;
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0) return NULL;
    CFPropertyListRef plist = NULL;
    static uint8_t buf[16384];
    ssize_t n = -1;
    if (fstat(fd, &st) == 0 && S_ISREG(st.st_mode) && st.st_uid == geteuid() && (st.st_mode & 077) == 0) n = read(fd, buf, sizeof buf);
    close(fd);
    unlink(path);
    if (n > 0 && n < (ssize_t)sizeof buf) {
        CFDataRef d = CFDataCreate(NULL, buf, n);
        plist = CFPropertyListCreateWithData(NULL, d, kCFPropertyListImmutable, NULL, NULL);
        CFRelease(d);
    }
    memset_s(buf, sizeof buf, 0, sizeof buf);
    return plist && CFGetTypeID(plist) == CFDictionaryGetTypeID() ? plist : NULL;
}

static int take_start_file(CFDictionaryRef d) {
    char path[1024], host[64], *port;
    if (!text_of(CFDictionaryGetValue(d, CFSTR("status")), g_status, sizeof g_status)) return 0;
    if (text_of(CFDictionaryGetValue(d, CFSTR("log")), path, sizeof path)) {
        int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW | O_CLOEXEC, 0600);
        if (fd >= 0) g_log = fdopen(fd, "w");
    }
    CFTypeRef v = CFDictionaryGetValue(d, CFSTR("servers"));
    if (v && !text_of(v, g_servers, sizeof g_servers)) return 0;
    snprintf(host, sizeof host, "%s", g_servers);
    struct in_addr a;
    if (!(port = strchr(host, ':'))) return 0;
    *port++ = 0;
    if (!parse_host(host, &a) || !*port || strlen(port) > 5 || strspn(port, "0123456789") != strlen(port)) return 0;
    CFArrayRef hosts = CFDictionaryGetValue(d, CFSTR("hosts"));
    if (hosts) {
        if (CFGetTypeID(hosts) != CFArrayGetTypeID() || CFArrayGetCount(hosts) > 8) return 0;
        for (CFIndex i = 0; i < CFArrayGetCount(hosts); i++)
            if (!text_of(CFArrayGetValueAtIndex(hosts, i), host, sizeof host) || !parse_host(host, &g_hosts[g_nHosts++])) return 0;
    } else parse_host("127.0.0.1", &g_hosts[g_nHosts++]);
    CFDictionaryRef options = CFDictionaryGetValue(d, CFSTR("options"));
    if (options) {
        if (CFGetTypeID(options) != CFDictionaryGetTypeID()) return 0;
        CFTypeRef token = CFDictionaryGetValue(options, CFSTR("WEB_TOKEN"));
        if (token && !(g_token = encrypt_token(token))) return 0;
        CFMutableDictionaryRef rest = CFDictionaryCreateMutableCopy(NULL, 0, options);
        CFDictionaryRemoveValue(rest, CFSTR("WEB_TOKEN"));
        g_options = rest;
    }
    return 1;
}

/* ================================================================== what the client may see and reach */
#define REPLACE(name, original) \
    __attribute__((used, section("__DATA,__interpose"))) static struct { const void *mine, *theirs; } \
        i_##name = { (const void *)my_##name, (const void *)original }

/* -- Battle.net's settings (and those of Blizzard's own programs) */
static int foreign_domain(CFStringRef app) {
    if (!app) return 0;
    return CFStringHasPrefix(app, CFSTR(OWN_DOMAIN)) || CFStringFindWithOptions(app, CFSTR(BATTLENET), CFRangeMake(0, CFStringGetLength(app)), kCFCompareCaseInsensitive, NULL)
        || CFStringFindWithOptions(app, CFSTR("com.blizzard."), CFRangeMake(0, CFStringGetLength(app)), kCFCompareCaseInsensitive, NULL);
}

static CFPropertyListRef answer(CFStringRef key) {
    static const CFStringRef prefix = CFSTR("Launch Options/WoW/");
    static pthread_mutex_t once = PTHREAD_MUTEX_INITIALIZER;
    CFPropertyListRef r = NULL;
    if (!CFStringHasPrefix(key, prefix)) return NULL;
    CFStringRef name = CFStringCreateWithSubstring(NULL, key, CFRangeMake(CFStringGetLength(prefix), CFStringGetLength(key) - CFStringGetLength(prefix)));
    if (CFEqual(name, CFSTR("WEB_TOKEN"))) {
        pthread_mutex_lock(&once);
        r = g_token;                           /* the caller releases it, and with it the last copy here */
        g_token = NULL;
        pthread_mutex_unlock(&once);
    } else if (g_options && (r = CFDictionaryGetValue(g_options, name))) CFRetain(r);
    CFRelease(name);
    return r;
}

static void log_setting(const char *what, CFStringRef key, CFStringRef app, const char *result) {
    char k[256] = "?", a[128] = "?";
    CFStringGetCString(key, k, sizeof k, kCFStringEncodingUTF8);
    CFStringGetCString(app, a, sizeof a, kCFStringEncodingUTF8);
    say("setting %s [%s] %s: %s", what, a, k, result);
}

static CFPropertyListRef my_CopyAppValue(CFStringRef key, CFStringRef app) {
    if (!foreign_domain(app)) return CFPreferencesCopyAppValue(key, app);
#ifdef TEST_WITHOUT_REDIRECT                   /* (a test build shows that its made-up settings would be read) */
    CFPropertyListRef r = CFPreferencesCopyAppValue(key, app);
    log_setting("read", key, app, r ? "FOUND, REDIRECT IS OFF" : "none");
#else
    CFPropertyListRef r = answer(key);
    log_setting("read", key, app, r ? "from the launcher" : "none");
#endif
    return r;
}
static CFPropertyListRef my_CopyValue(CFStringRef key, CFStringRef app, CFStringRef user, CFStringRef host) {
    return foreign_domain(app) ? NULL : CFPreferencesCopyValue(key, app, user, host);
}
static void my_SetAppValue(CFStringRef key, CFPropertyListRef value, CFStringRef app) {
    if (foreign_domain(app)) log_setting("write", key, app, "dropped");
    else CFPreferencesSetAppValue(key, value, app);
}
static void my_SetValue(CFStringRef key, CFPropertyListRef value, CFStringRef app, CFStringRef user, CFStringRef host) {
    if (foreign_domain(app)) log_setting("write", key, app, "dropped");
    else CFPreferencesSetValue(key, value, app, user, host);
}
static Boolean my_AppSynchronize(CFStringRef app) { return foreign_domain(app) ? true : CFPreferencesAppSynchronize(app); }
REPLACE(CopyAppValue, CFPreferencesCopyAppValue);
REPLACE(CopyValue, CFPreferencesCopyValue);
REPLACE(SetAppValue, CFPreferencesSetAppValue);
REPLACE(SetValue, CFPreferencesSetValue);
REPLACE(AppSynchronize, CFPreferencesAppSynchronize);

/* -- the same as files. The client has no such path for "net.battle"; this is the second lock on the door. */
static int foreign_path(const char *p) {
    static const char *const parts[] = { ("/Library/Preferences/" BATTLENET), "/Library/Preferences/com.blizzard.",
                                         "/Library/Application Support/Battle.net", "/Users/Shared/Battle.net", "/Users/Shared/Blizzard" };
    for (size_t i = 0; p && i < sizeof parts / sizeof *parts; i++) if (strcasestr(p, parts[i])) return 1;
    return 0;
}
static int no_file(const char *p) {
    if (!foreign_path(p)) return 0;
    say("file of Battle.net asked for: refused");
    errno = ENOENT;
    return 1;
}
static int my_open(const char *p, int flags, ...) {
    va_list ap;
    va_start(ap, flags);
    int mode = flags & O_CREAT ? va_arg(ap, int) : 0;
    va_end(ap);
    return no_file(p) ? -1 : open(p, flags, mode);
}
static FILE *my_fopen(const char *p, const char *mode) { return no_file(p) ? NULL : fopen(p, mode); }
extern FILE *fopen_ext(const char *, const char *) __asm("_fopen$DARWIN_EXTSN");
static FILE *my_fopen_ext(const char *p, const char *mode) { return no_file(p) ? NULL : fopen_ext(p, mode); }
static DIR *my_opendir(const char *p) { return no_file(p) ? NULL : opendir(p); }
REPLACE(open, open);
REPLACE(fopen, fopen);
REPLACE(fopen_ext, fopen_ext);
REPLACE(opendir, opendir);

/* -- the network */
static int allowed(const struct sockaddr *a) {
    if (!a) return 0;
    if (a->sa_family != AF_INET && a->sa_family != AF_INET6) return 1;      /* (the system's own local sockets) */
    char s[INET6_ADDRSTRLEN] = "?";
    if (a->sa_family == AF_INET) {
        const struct sockaddr_in *in = (const struct sockaddr_in *)a;
        for (int i = 0; atomic_load(&g_ready) && i < g_nHosts; i++) if (in->sin_addr.s_addr == g_hosts[i].s_addr) return 1;
        inet_ntop(AF_INET, &in->sin_addr, s, sizeof s);
    } else inet_ntop(AF_INET6, &((const struct sockaddr_in6 *)a)->sin6_addr, s, sizeof s);
    say("connection to %s refused%s", s, atomic_load(&g_ready) ? "" : " (not ready yet)");
    return 0;
}
static int my_connect(int s, const struct sockaddr *a, socklen_t n) {
    if (allowed(a)) return connect(s, a, n);
    errno = ECONNREFUSED;
    return -1;
}
static int my_connectx(int s, const sa_endpoints_t *e, sae_associd_t id, unsigned int flags, const struct iovec *iov, unsigned int n, size_t *len, sae_connid_t *conn) {
    if (e && allowed(e->sae_dstaddr)) return connectx(s, e, id, flags, iov, n, len, conn);
    errno = ECONNREFUSED;
    return -1;
}
static ssize_t my_sendto(int s, const void *b, size_t n, int flags, const struct sockaddr *a, socklen_t alen) {
    if (!a || allowed(a)) return sendto(s, b, n, flags, a, alen);
    errno = EHOSTUNREACH;
    return -1;
}
/* names are not looked up: only addresses in numbers that are allowed, and "localhost" */
static int allowed_name(const char *host) {
    struct in_addr a;
    if (!host || !strcmp(host, "localhost")) return 1;
    if (parse_host(host, &a)) for (int i = 0; i < g_nHosts; i++) if (a.s_addr == g_hosts[i].s_addr) return 1;
    say("name %s not looked up", host);
    return 0;
}
static int my_getaddrinfo(const char *host, const char *service, const struct addrinfo *hints, struct addrinfo **out) {
    if (allowed_name(host)) return getaddrinfo(host, service, hints, out);
    if (out) *out = NULL;
    return EAI_NONAME;
}
static struct hostent *my_gethostbyname(const char *host) {
    if (allowed_name(host)) return gethostbyname(host);
    h_errno = HOST_NOT_FOUND;
    return NULL;
}
static CFDictionaryRef my_proxies(SCDynamicStoreRef store) {
    (void)store;
    return CFDictionaryCreate(NULL, NULL, NULL, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
}
REPLACE(connect, connect);
REPLACE(connectx, connectx);
REPLACE(sendto, sendto);
REPLACE(getaddrinfo, getaddrinfo);
REPLACE(gethostbyname, gethostbyname);
REPLACE(proxies, SCDynamicStoreCopyProxies);

/* -- the microphone: the client asks macOS for it while starting unless it is told that this has been answered. "Yes"
 * is the answer after which it does nothing more ("no" can open the system settings); nothing records: the voice chat
 * helper is not part of the copy. */
static long my_authorization(id self, SEL sel, id type) { (void)self; (void)sel; (void)type; return 3; }
static void my_request(id self, SEL sel, id type, void (^done)(BOOL)) { (void)self; (void)sel; (void)type; if (done) done(NO); }
static void no_microphone(void) {
    /* The class puts other methods in place when it gets its first message (macOS 27), so that comes first. That may call
     * the client's "operator new": only once the client's code is decrypted. */
    Class c = (Class)objc_getClass("AVCaptureDevice");
    if (c) ((Class (*)(Class, SEL))objc_msgSend)(c, sel_registerName("class"));
    Method a = c ? class_getClassMethod(c, sel_registerName("authorizationStatusForMediaType:")) : NULL;
    Method r = c ? class_getClassMethod(c, sel_registerName("requestAccessForMediaType:completionHandler:")) : NULL;
    if (a) method_setImplementation(a, (IMP)my_authorization);
    if (r) method_setImplementation(r, (IMP)my_request);
    say("microphone question: %s", a && r ? "off" : "not found, macOS may ask");
}

/* ================================================================== changing the client's memory */
/* While decrypting, the client unmaps __TEXT and maps new pages: a plain load from another thread could fault. */
static int safe_read(const void *addr, void *buf, size_t n) {
    vm_size_t got = 0;
    return vm_read_overwrite(mach_task_self(), (vm_address_t)addr, n, (vm_address_t)buf, &got) == KERN_SUCCESS && got == n;
}

static int write_text(uint8_t *addr, const void *src, size_t n) {
    vm_address_t page = (vm_address_t)addr & ~(vm_address_t)(vm_page_size - 1);
    vm_size_t len = (((vm_address_t)addr + n + vm_page_size - 1) & ~(vm_address_t)(vm_page_size - 1)) - page;
    if (vm_protect(mach_task_self(), page, len, FALSE, VM_PROT_READ | VM_PROT_WRITE | VM_PROT_COPY) != KERN_SUCCESS) return 0;
    memcpy(addr, src, n);
    vm_protect(mach_task_self(), page, len, FALSE, VM_PROT_READ | VM_PROT_EXECUTE);
    sys_icache_invalidate(addr, n);
    return memcmp(addr, src, n) == 0;
}

static uint8_t *find_data(const void *pat, size_t len, size_t *count) {
    uint8_t *first = NULL;
    *count = 0;
    for (uint8_t *p = g_dataLo; p + len <= g_dataHi; p++) {
        p = memchr(p, *(const uint8_t *)pat, (size_t)(g_dataHi - p));
        if (!p || p + len > g_dataHi) break;
        if (memcmp(p, pat, len) == 0) { if (!first) first = p; (*count)++; }
    }
    return first;
}

typedef struct { const char *name; const void *pattern; size_t plen; const void *data; size_t dlen; uint8_t *at; } DataPatch;

/* all of them are looked for before the first one is written */
static void patch_data(DataPatch *p, size_t n) {
    char text[200];
    for (size_t i = 0; i < n; i++) {
        size_t count;
        p[i].at = find_data(p[i].pattern, p[i].plen, &count);
        snprintf(text, sizeof text, "%s: found %zu times instead of once", p[i].name, count);
        if (count != 1 || p[i].at + p[i].dlen > g_dataHi) fail(EXIT_DATA, text);
    }
    for (size_t i = 0; i < n; i++) {
        snprintf(text, sizeof text, "%s: could not be written", p[i].name);
        if (!write_text(p[i].at, p[i].data, p[i].dlen)) fail(EXIT_DATA, text);
    }
    say("%zu places in the data changed", n);
}

/* ================================================================== the three places in the code */
typedef struct {
    const char *name;
    size_t off;                    /* in __text */
    uint8_t oldb[24], newb[24];
    size_t len;
    int found;                     /* different matches in the last search */
    int done;
} Site;

enum { SITE_CERTBUNDLE, SITE_SEED, SITE_CERTCHECK, NSITE };
static Site g_site[NSITE] = { { .name = "certificate bundle" }, { .name = "seed" }, { .name = "certificate name" } };

static void site_hit(Site *s, size_t off, const void *newb, size_t len) {
    if (s->done || (s->found && s->off == off)) return;
    if (s->found++ == 0) {
        s->off = off;
        s->len = len;
        memcpy(s->oldb, g_copy + off, len);
        memcpy(s->newb, newb, len);
    }
}

static uint32_t W(size_t i) { uint32_t w; memcpy(&w, g_copy + i * 4, 4); return w; }
static uint64_t PC(size_t i) { return g_textAddr + i * 4; }
static int64_t sx(uint64_t v, int bits) { return (int64_t)(v << (64 - bits)) >> (64 - bits); }

static int is_bl(uint32_t w) { return (w & 0xFC000000u) == 0x94000000u || (w & 0xFFFFFC1Fu) == 0xD63F0000u; }
static int is_ret(uint32_t w) { return w == 0xD65F03C0u; }
/* b.cond / cbz / cbnz / tbz / tbnz: 1 and the target */
static int cond_target(uint32_t w, uint64_t pc, uint64_t *t) {
    if ((w & 0xFF000010u) == 0x54000000u || (w & 0x7E000000u) == 0x34000000u) { *t = pc + (uint64_t)(sx((w >> 5) & 0x7FFFF, 19) * 4); return 1; }
    if ((w & 0x7E000000u) == 0x36000000u) { *t = pc + (uint64_t)(sx((w >> 5) & 0x3FFF, 14) * 4); return 1; }
    return 0;
}
static int is_flow(uint32_t w) { uint64_t t; return cond_target(w, 0, &t) || (w & 0x7C000000u) == 0x14000000u || (w & 0xFE000000u) == 0xD6000000u; }
static int movz_w(uint32_t w, uint32_t imm) { return (w & 0xFFE00000u) == 0x52800000u && ((w >> 5) & 0xFFFFu) == imm ? (int)(w & 31) : -1; }
static int movk_w16(uint32_t w, uint32_t imm) { return (w & 0xFFE00000u) == 0x72A00000u && ((w >> 5) & 0xFFFFu) == imm ? (int)(w & 31) : -1; }
/* adr xd / adrp xd + add xd,xd,#lo (within 3 words): 1, the register and the address */
static int addr_of(size_t i, size_t n, int *rd, uint64_t *a) {
    uint32_t w = W(i);
    if ((w & 0x1F000000u) != 0x10000000u) return 0;
    int64_t imm = sx(((w >> 29) & 3) | (((w >> 5) & 0x7FFFF) << 2), 21);
    *rd = (int)(w & 31);
    if (!(w & 0x80000000u)) { *a = PC(i) + (uint64_t)imm; return 1; }   /* adr */
    uint64_t page = (PC(i) & ~0xFFFULL) + (uint64_t)(imm << 12);
    for (size_t k = i + 1; k <= i + 3 && k < n; k++) {
        uint32_t x = W(k);
        if ((x & 0xFFC00000u) == 0x91000000u && (int)((x >> 5) & 31) == *rd) { *a = page + ((x >> 10) & 0xFFF); *rd = (int)(x & 31); return 1; }
    }
    return 0;
}
static uint32_t enc_adrp(uint64_t pc, uint64_t target, uint32_t rd) {
    int64_t imm = (int64_t)((target & ~0xFFFULL) - (pc & ~0xFFFULL)) >> 12;
    return 0x90000000u | (((uint32_t)imm & 3u) << 29) | ((((uint32_t)(imm >> 2)) & 0x7FFFFu) << 5) | rd;
}

/* The certificate bundle is taken unsigned: movz/movk wD,#0x148505 -> call -> cbz/tbz w0 (early return when false):
 * that branch becomes unconditional */
static void find_certbundle(size_t n) {
    for (size_t i = 12; i + 40 < n; i++) {
        int rd = movz_w(W(i), 0x8505);
        if (rd < 0) continue;
        size_t kpos = SIZE_MAX;
        for (size_t k = i - 12; k <= i + 12; k++) if (k != i && movk_w16(W(k), 0x14) == rd) { kpos = k; break; }
        if (kpos == SIZE_MAX) continue;
        size_t from = (kpos > i ? kpos : i) + 1, call = SIZE_MAX;
        for (size_t k = from; k < from + 20 && k < n; k++) { if (is_bl(W(k))) { call = k; break; } if (is_ret(W(k))) break; }
        if (call == SIZE_MAX) continue;
        for (size_t j = call + 1; j <= call + 8 && j < n; j++) {
            uint32_t x = W(j);
            if ((x & 0xFF00001Fu) == 0x34000000u || (x & 0xFFF8001Fu) == 0x36000000u) {       /* cbz w0 / tbz w0,#0 */
                uint64_t t; cond_target(x, PC(j), &t);
                uint32_t b = 0x14000000u | ((uint32_t)((int64_t)(t - PC(j)) / 4) & 0x03FFFFFFu);
                site_hit(&g_site[SITE_CERTBUNDLE], j * 4, &b, 4);
                break;
            }
            if (is_flow(x)) break;
        }
    }
}

/* The seed of the world login: movz/movk wN,#0x576f57 ; str wN,[xB,#o] ; adr xF,<fn> ; str xF,[xB,#o+0x10]: <fn> now
 * copies the first 16 bytes of the signature modulus (the proxy's SeedHex 179D3DC3235629D07113A9B3867F97A7) */
static void find_seed(size_t n, uint64_t sig) {
    for (size_t i = 0; i + 12 < n; i++) {
        int rn = movz_w(W(i), 0x6f57);
        if (rn < 0 || movk_w16(W(i + 1), 0x57) != rn) continue;
        int base = -1, fr = -1; int64_t off = -1; uint64_t fn = 0;
        for (size_t k = i + 2; k <= i + 10 && k < n; k++) {
            uint32_t x = W(k); int r; uint64_t a;
            if ((x & 0xFFC00000u) == 0xB9000000u && (int)(x & 31) == rn) { base = (int)((x >> 5) & 31); off = (int64_t)((x >> 10) & 0xFFF) * 4; continue; }
            if (addr_of(k, n, &r, &a)) { fr = r; fn = a; continue; }
            if ((x & 0xFFC00000u) == 0xF9000000u && (int)(x & 31) == fr && (int)((x >> 5) & 31) == base && (int64_t)((x >> 10) & 0xFFF) * 8 == off + 0x10) {
                if (fn < g_textAddr || fn + 20 > g_textAddr + g_textSize) break;
                uint32_t stub[5] = { enc_adrp(fn, sig, 1), 0x91000021u | ((uint32_t)(sig & 0xFFF) << 10), 0x3dc00020u, 0x3d800000u, 0xd65f03c0u };
                site_hit(&g_site[SITE_SEED], (size_t)(fn - g_textAddr), stub, sizeof stub);
                break;
            }
        }
    }
}

/* The proxy's certificate is for "*.*": bl <check> ; mov xS,x0 ; tbnz w0,#0,<ok>, before the code that refers to
 * "Could not validate common name.": mov xS,x0 becomes mov x0,#1 */
static void find_certcheck(size_t n) {
    static const char message[] = "Could not validate common name. ";
    size_t count;
    uint8_t *p = find_data(message, sizeof message, &count);
    if (count != 1) return;
    uint64_t s = (uint64_t)((uintptr_t)p - g_slide);
    for (size_t i = 0; i + 4 < n; i++) {
        int rd; uint64_t a;
        if ((W(i) & 0x9F000000u) != 0x90000000u || !addr_of(i, n, &rd, &a) || a != s) continue;
        for (size_t j = i; j-- > 0 && j + 64 > i;) {
            uint32_t m = W(j + 1), t = W(j + 2); uint64_t ok;
            if (!is_bl(W(j)) || (m & 0xFFFFFFE0u) != 0xAA0003E0u || (t & 0xFFF8001Fu) != 0x37000000u) continue;
            cond_target(t, PC(j + 2), &ok);
            if (ok > PC(i)) { uint32_t yes = 0xD2800020u; site_hit(&g_site[SITE_CERTCHECK], (j + 1) * 4, &yes, 4); }
            break;
        }
    }
}

/* ================================================================== waiting for the decryption, then the code */
#define NSAMPLE 256
static size_t g_sampleOff[NSAMPLE];
static uint8_t (*g_sample)[4096];
static thread_act_array_t g_threads;
static mach_msg_type_number_t g_nThreads;

static void suspend_others(void) {
    thread_t self = mach_thread_self();
    if (task_threads(mach_task_self(), &g_threads, &g_nThreads) != KERN_SUCCESS) g_nThreads = 0;
    for (mach_msg_type_number_t i = 0; i < g_nThreads; i++) if (g_threads[i] != self) thread_suspend(g_threads[i]);
    mach_port_deallocate(mach_task_self(), self);
}

static void resume_others(void) {
    thread_t self = mach_thread_self();
    for (mach_msg_type_number_t i = 0; i < g_nThreads; i++) {
        if (g_threads[i] != self) thread_resume(g_threads[i]);
        mach_port_deallocate(mach_task_self(), g_threads[i]);
    }
    mach_port_deallocate(mach_task_self(), self);
    if (g_nThreads) vm_deallocate(mach_task_self(), (vm_address_t)g_threads, g_nThreads * sizeof(thread_t));
    g_nThreads = 0;
}

static int bytes_at(const Site *s, const uint8_t *want) {
    uint8_t cur[24];
    return safe_read(g_text + s->off, cur, s->len) && memcmp(cur, want, s->len) == 0;
}

static int decrypted(void) {
    static uint8_t page[4096];
    for (size_t i = 0; i < NSAMPLE; i++)
        if (!safe_read(g_text + g_sampleOff[i], page, sizeof page) || memcmp(page, g_sample[i], 4096) == 0) return 0;
    return 1;
}

/* the number of places that hold the new code; writes those found exactly once. Other threads are stopped. */
static int apply_sites(void) {
    int ok = 0;
    for (int i = 0; i < NSITE; i++) {
        Site *s = &g_site[i];
        if (!s->done && s->found != 1) continue;
        if (bytes_at(s, s->newb) || (bytes_at(s, s->oldb) && write_text(g_text + s->off, s->newb, s->len))) { s->done = 1; ok++; }
    }
    return ok;
}

static void *watch(void *arg) {
    (void)arg;
    while (!decrypted()) {
        if (now() - g_t0 > 60) fail(EXIT_DECRYPT, "the client did not decrypt its code within 60 seconds");
        usleep(1000);
    }
    /* The pages change in more than one pass: search until each place is found, up to 10 s. A place matches only once
     * its code is decrypted. Nothing may allocate while the client is stopped. */
    double start = now();
    size_t n = g_textSize / 4;
    int ok = 0;
    while (ok != NSITE) {
        for (int i = 0; i < NSITE; i++) if (!g_site[i].done) g_site[i].found = 0;
        suspend_others();
        if (safe_read(g_text, g_copy, g_textSize)) {
            find_certbundle(n);
            find_seed(n, g_sigSlot);
            find_certcheck(n);
            ok = apply_sites();
        }
        resume_others();
        if (ok != NSITE && now() - start > 10) {
            char text[200];
            for (int i = 0; i < NSITE; i++) if (!g_site[i].done) {
                snprintf(text, sizeof text, "%s: found %d times instead of once, or could not be written", g_site[i].name, g_site[i].found);
                fail(EXIT_CODE, text);
            }
        }
        if (ok != NSITE) usleep(20000);
    }
    free(g_copy);
    free(g_sample);
    no_microphone();
    atomic_store(&g_ready, 1);
    say("%d places in the code changed; connections allowed", ok);
    status("ready", 0, "");

    static const unsigned pauses[] = { 500, 2000, 5000, 15000 };
    for (size_t k = 0; k < sizeof pauses / sizeof *pauses; k++) {
        usleep(pauses[k] * 1000);
        int bad = 0;
        for (int i = 0; i < NSITE; i++) if (!bytes_at(&g_site[i], g_site[i].newb)) bad++;
        if (!bad) continue;
        say("%d places in the code were overwritten: changed again", bad);
        suspend_others();
        ok = apply_sites();
        resume_others();
        if (ok != NSITE) fail(EXIT_CODE, "the client changed its code back");
    }
    return NULL;
}

/* ================================================================== the start */
#ifndef EMBERKINPATCH_TEST         /* (tests include this file and call its parts) */
__attribute__((constructor))
#endif
static void emberkinpatch_init(void) {
    g_t0 = now();
    const char *path = getenv("EMBERKIN_CLIENT_START");
    CFDictionaryRef start = path ? read_start_file(path) : NULL;
    unsetenv("EMBERKIN_CLIENT_START");
    if (!start || !take_start_file(start)) {
        if (!path) CFUserNotificationDisplayNotice(20, kCFUserNotificationNoteAlertLevel, NULL, NULL, NULL, CFSTR("Emberkin"),
            CFSTR("Please start the game from Emberkin.\nBitte das Spiel aus Emberkin starten."), NULL);
        fail(EXIT_START, path ? "the start file is missing or not valid" : "not started by Emberkin");
    }
    CFRelease(start);

    const struct mach_header_64 *mh = NULL;
    for (uint32_t i = 0; i < _dyld_image_count() && !mh; i++) {
        const struct mach_header *h = _dyld_get_image_header(i);
        if (h && h->filetype == MH_EXECUTE) { mh = (const struct mach_header_64 *)h; g_slide = _dyld_get_image_vmaddr_slide(i); }
    }
    const struct section_64 *text = NULL;
    uint64_t end = 0;
    int same = 0;
    const struct load_command *lc = mh ? (const struct load_command *)(mh + 1) : NULL;
    for (uint32_t i = 0; mh && i < mh->ncmds; i++, lc = (const struct load_command *)((const uint8_t *)lc + lc->cmdsize)) {
        if (lc->cmd == LC_UUID) same = !memcmp(((const struct uuid_command *)lc)->uuid, CLIENT_UUID, 16);
        if (lc->cmd != LC_SEGMENT_64 || strncmp(((const struct segment_command_64 *)lc)->segname, "__TEXT", 16)) continue;
        const struct segment_command_64 *seg = (const struct segment_command_64 *)lc;
        const struct section_64 *sec = (const struct section_64 *)(seg + 1);
        end = seg->vmaddr + seg->vmsize;
        for (uint32_t k = 0; k < seg->nsects; k++) if (!strncmp(sec[k].sectname, "__text", 16)) text = &sec[k];
    }
    char version[64] = "";
    CFBundleRef bundle = CFBundleGetMainBundle();
    if (bundle) text_of(CFBundleGetValueForInfoDictionaryKey(bundle, CFSTR("CFBundleVersion")), version, sizeof version);
    if (!same || !text || strcmp(version, BUILD)) fail(EXIT_CLIENT, "this is not the Mac client " BUILD " (arm64)");
    g_textAddr = text->addr;
    g_textSize = (size_t)text->size;
    g_text = (uint8_t *)(uintptr_t)(text->addr + g_slide);
    g_dataLo = g_text + g_textSize;
    g_dataHi = (uint8_t *)(uintptr_t)(end + g_slide);

    static const uint8_t connectTo[8] = { 0x91, 0xD5, 0x9B, 0xB7, 0xD4, 0xE1, 0x83, 0xA5 };
    static const uint8_t gameCrypto[8] = { 0x71, 0xFD, 0xFA, 0x60, 0x14, 0x0D, 0xF2, 0x05 };
    static const uint8_t signature[8] = { 0x35, 0xFF, 0x17, 0xE7, 0x33, 0xC4, 0xD3, 0xD4 };
    static const char portal[] = ".actual.battle.net", noPortal[sizeof portal];
    static const char telemetry[] = "telemetry-in.battle.net", noTelemetry[sizeof telemetry] = "telemetry.invalid";
    static const char versions[] = "http://%s.patch.battle.net:1119/%s/versions", cdns[] = "http://%s.patch.battle.net:1119/%s/cdns";
    static const char domain[] = "\0" BATTLENET, ownDomain[] = "\0" OWN_DOMAIN;     /* (the whole string, not a part of one) */
    char newVersions[sizeof versions] = "", newCdns[sizeof cdns] = "";
    if (snprintf(newVersions, sizeof newVersions, "http://%s/%%s/%%s/versions", g_servers) >= (int)sizeof newVersions
        || snprintf(newCdns, sizeof newCdns, "http://%s/%%s/%%s/cdns", g_servers) >= (int)sizeof newCdns) fail(EXIT_START, "the server address is too long");
    DataPatch data[] = {
        { "key ConnectTo", connectTo, 8, ARC_RSA_MODULUS, 256, NULL },
        { "key GameCrypto", gameCrypto, 8, ARC_RSA_MODULUS, 256, NULL },
        { "key signature", signature, 8, ARC_SIGNATURE_MODULUS, 256, NULL },
        { "certificate bundle", "{\"Created\":", 11, ARC_CERT_BUNDLE, sizeof ARC_CERT_BUNDLE, NULL },
        { "portal", portal, sizeof portal, noPortal, sizeof noPortal, NULL },
        { "versions address", versions, sizeof versions, newVersions, sizeof newVersions, NULL },
        { "CDN address", cdns, sizeof cdns, newCdns, sizeof newCdns, NULL },
        { "telemetry host", telemetry, sizeof telemetry, noTelemetry, sizeof noTelemetry, NULL },
        { "Battle.net settings", domain, sizeof domain, ownDomain, sizeof ownDomain, NULL },
    };
    patch_data(data, sizeof data / sizeof *data);
    g_sigSlot = (uint64_t)((uintptr_t)data[2].at - g_slide);

    size_t pages = g_textSize / 4096;
    g_sample = malloc(NSAMPLE * 4096);
    g_copy = malloc(g_textSize);
    if (!g_sample || !g_copy || pages < NSAMPLE) fail(EXIT_CODE, "no memory for the search");
    for (size_t i = 0; i < NSAMPLE; i++) {
        g_sampleOff[i] = (i * pages / NSAMPLE) * 4096;
        if (!safe_read(g_text + g_sampleOff[i], g_sample[i], 4096)) fail(EXIT_CODE, "the code is not readable");
    }
    pthread_t th;
    if (pthread_create(&th, NULL, watch, NULL)) fail(EXIT_CODE, "no thread for the search");
    pthread_detach(th);
}
