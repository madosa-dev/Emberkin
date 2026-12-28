/*
 * emberkinpatch.dylib - lets the native Mac client 1.14.2.42597 (arm64, no other) play on Emberkin's own server.
 * The changed copy of the client (app.py) loads it itself. nativeclient.py "start" hands it one file, named in the
 * environment variable EMBERKIN_CLIENT_START: .../start-XXXXXXXX/start.plist, 0600, in a folder made for this one start
 * that only the user can open. It is deleted here as soon as it is read; a file anywhere else, or one that is not ours, is
 * neither read nor deleted. Once it is accepted, two files are written beside it, and never over one that is not ours:
 *
 *   status.json   "ready" or the reason of a failure, for the launcher
 *   client.log    what happened; names of settings only, never a value
 *
 * The property list:
 *
 *   emberkin  "start-1"
 *   servers   "host:port" for the client's version and CDN requests, in numbers (127.0.0.1:9: nobody answers)
 *   ports     the ports of the proxy on 127.0.0.1: the client may connect to these and to nothing else
 *   options   what the client's launcher login reads as Battle.net's "Launch Options/WoW/..." (WEB_TOKEN in plain)
 *   files     optional, own files for file IDs: "folder" and "names" (ID -> path below that folder)
 *
 * In this order:
 *   1. Without that file, in any other build, or if one place to change is not found exactly once, the client ends
 *      with a message and an exit code (below). Until every change is in place it gets no connection at all.
 *      Then macOS's sandbox closes for the whole run what the client has no business with (SANDBOX below): it holds
 *      whichever way the client takes, 4. only gives it an answer it can live with.
 *   2. Its data is changed before any client code runs: keys and certificate bundle (Arctium's data, trusting the
 *      proxy's certificate), portal suffix, version and CDN addresses, telemetry host, and the name of Battle.net's
 *      settings, "net.battle".
 *   3. Its code is encrypted on disk and decrypts itself while starting. A thread waits for that, stops the other
 *      threads, finds the three places by pattern and changes them, until the code has come to rest. A thread that cannot
 *      be stopped, a page that does not get its protection back, a second match or a changed place that does not stay
 *      changed ends the client.
 *   4. For the whole run: Battle.net's settings, files and folders do not exist for the client. The only answers come
 *      from "options", WEB_TOKEN once. Connections go to "ports" on 127.0.0.1 only. No system proxy, no microphone.
 *   5. With "files", four more places are changed in the code that has come to rest, all of them or none (OWN FILES
 *      below). If anything about that is not as expected, the client starts without own files, and status.json says why.
 *
 * The client's own settings are kept by its bundle identifier; app.py gives the copy one of its own.
 *
 * Exit codes: 71 not started by Emberkin or a bad start file, 72 another client, 73 a place in the data, 74 a place in
 * the code, 75 the code was not decrypted in time, 76 macOS did not accept the sandbox.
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
#include <mach/mach_vm.h>
#include <mach/thread_status.h>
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
#include <sys/mman.h>
#include <sys/param.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include "arctium_data.h"

#if !defined(__arm64__)
#error "arm64 only"
#endif

enum { EXIT_START = 71, EXIT_CLIENT = 72, EXIT_DATA = 73, EXIT_CODE = 74, EXIT_DECRYPT = 75, EXIT_SANDBOX = 76 };

/* What a finished library says about itself: app.py and build_release.py refuse one that is not for players. */
#if defined(EMBERKINPATCH_TEST) || defined(EMBERKINPATCH_CHANGED) || defined(OWN_DOMAIN)
__attribute__((used)) static const char g_kind[] = "EMBERKIN-NATIVE-CLIENT-TEST-BUILD";
#else
__attribute__((used)) static const char g_kind[] = "EMBERKIN-NATIVE-CLIENT-1";
#endif

#define BUILD "1.14.2.42597"
#define IDENTIFIER "emberkin.client.classic"        /* as in app.py */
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
static int g_folder = -1;                      /* the folder of this start, once its orders are accepted */
static int g_log = -1;
static char g_servers[64] = "127.0.0.1:9";
#define MAX_PORTS 8
static uint16_t g_ports[MAX_PORTS];            /* of the proxy, on 127.0.0.1 */
static int g_nPorts;
static CFDictionaryRef g_options;
static CFDataRef g_token;                      /* WEB_TOKEN as the client expects it; given out once */

/* own files (OWN FILES below) */
typedef struct { int32_t id; const char *path; } Own;
#define MAX_OWN 4096
#define MAX_OWN_PATH 259                       /* as on Windows: the client's own table has room for that much */
static const Own *g_own;                       /* sorted by ID; cannot be written to once it is made */
static size_t g_nOwn;
static char g_ownFolder[1024];                 /* empty: none wanted, or not usable */
static char g_ownWhy[160];                     /* why there are none although some were wanted */
__attribute__((used)) static atomic_int g_ownOn;         /* all four places are changed: the table counts */
static atomic_uint g_ownAsked;

static double now(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + ts.tv_nsec / 1e9;
}

/* Without stdio and without memory of its own: it is also called while the other threads are stopped, and one of them may
 * hold the lock of either. */
static void put(int fd, const char *text, size_t n) {
    while (fd >= 0 && n) {
        ssize_t done = write(fd, text, n);
        if (done <= 0) return;
        text += done;
        n -= (size_t)done;
    }
}

static void say(const char *fmt, ...) {
    char text[1000], line[1064];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(text, sizeof text, fmt, ap);
    va_end(ap);
    unsigned ms = (unsigned)((now() - g_t0) * 1000);
    int n = snprintf(line, sizeof line, "[emberkinpatch %2u.%03us] %s\n", ms / 1000, ms % 1000, text);
    put(2, line, (size_t)n);
    put(g_log, line, (size_t)n);
}

/* text: our own words only, without anything that JSON would have to escape */
static void status(const char *state, int code, const char *text) {
    static struct stat mine;                   /* the status.json we wrote */
    static int wrote;
    char line[1200];
    struct stat st, there;
    if (g_folder < 0) return;
    int fd = openat(g_folder, "status.new", O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
    if (fd < 0) return;
    int n = snprintf(line, sizeof line, "{\"state\": \"%s\", \"pid\": %d, \"code\": %d, \"message\": \"%s\", \"files\": %zu, \"files_problem\": \"%s\"}\n",
                     state, getpid(), code, text, atomic_load(&g_ownOn) ? g_nOwn : 0, g_ownWhy);
    put(fd, line, (size_t)n);
    int known = fstat(fd, &st) == 0;
    close(fd);
    /* the first one only where there is none, a later one only over our own */
    int over = wrote && fstatat(g_folder, "status.json", &there, AT_SYMLINK_NOFOLLOW) == 0 && there.st_ino == mine.st_ino && there.st_dev == mine.st_dev;
    if (known && renameatx_np(g_folder, "status.new", g_folder, "status.json", over ? 0 : RENAME_EXCL) == 0) { mine = st; wrote = 1; }
    else unlinkat(g_folder, "status.new", 0);
}

__attribute__((noreturn)) static void fail(int code, const char *text) {
    say("ends with code %d: %s", code, text);
    status("failed", code, text);
    _exit(code);
}

/* ================================================================== the start file */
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

#define START_FILE "start.plist"

/* The folder of `path` (.../start-XXXXXXXX/start.plist): reached without a single link, the user's own, closed to others.
 * -1 for any other. */
static int start_folder(const char *path) {
    char folder[1024];
    struct stat st;
    const char *name = path ? strrchr(path, '/') : NULL;
    if (!name || *path != '/' || strcmp(name, "/" START_FILE) || (size_t)(name - path) >= sizeof folder) return -1;
    memcpy(folder, path, (size_t)(name - path));
    folder[name - path] = 0;
    const char *last = strrchr(folder, '/');
    if (!last || strncmp(last, "/start-", 7)) return -1;
    int fd = open(folder, O_RDONLY | O_DIRECTORY | O_NOFOLLOW_ANY | O_CLOEXEC);
    if (fd >= 0 && (fstat(fd, &st) || st.st_uid != geteuid() || (st.st_mode & 077))) { close(fd); fd = -1; }
    return fd;
}

/* The orders in that folder, NULL when they are not ours; only ours are deleted, and they are used only when that worked. */
static CFDictionaryRef read_start_file(int folder) {
    static uint8_t buf[1 << 20];
    struct stat st;
    CFPropertyListRef plist = NULL;
    ssize_t n = -1;
    int fd = openat(folder, START_FILE, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return NULL;
    if (fstat(fd, &st) == 0 && S_ISREG(st.st_mode) && st.st_uid == geteuid() && st.st_nlink == 1 && (st.st_mode & 077) == 0) n = read(fd, buf, sizeof buf);
    close(fd);
    if (n > 0 && n < (ssize_t)sizeof buf) {
        CFDataRef d = CFDataCreate(NULL, buf, n);
        plist = CFPropertyListCreateWithData(NULL, d, kCFPropertyListImmutable, NULL, NULL);
        CFRelease(d);
    }
    memset_s(buf, sizeof buf, 0, sizeof buf);
    if (!plist) return NULL;
    CFTypeRef ours = CFGetTypeID(plist) == CFDictionaryGetTypeID() ? CFDictionaryGetValue(plist, CFSTR("emberkin")) : NULL;
    if (ours && CFEqual(ours, CFSTR("start-1")) && unlinkat(folder, START_FILE, 0) == 0) return plist;
    CFRelease(plist);
    return NULL;
}

static void own_off(const char *why) {
    atomic_store(&g_ownOn, 0);
    snprintf(g_ownWhy, sizeof g_ownWhy, "%s", why);
    say("without own files: %s", why);
}

/* A path of plain names: nothing that leads out of its folder, nothing that means something else to the client (it makes
 * '/' of '\\') or in the sandbox's rules. */
static int plain_path(const char *p) {
    for (const char *part = p;; part++) {
        size_t n = strcspn(part, "/");
        if (!n || (n == 1 && *part == '.') || (n == 2 && !strncmp(part, "..", 2))) return 0;
        for (size_t i = 0; i < n; i++) if ((uint8_t)part[i] < 32 || part[i] == 127 || part[i] == '\\' || part[i] == '"') return 0;
        part += n;
        if (!*part) return 1;
    }
}

static int by_id(const void *a, const void *b) {
    int32_t x = ((const Own *)a)->id, y = ((const Own *)b)->id;
    return (x > y) - (x < y);
}

/* "files" of the start file -> g_ownFolder and the table. One entry that is not right: no own files at all (nativeclient.py
 * has left out the rows it could not use). */
static void take_own_files(CFTypeRef files) {
    char name[16], path[1024];
    if (!files) return;
    CFTypeRef folder = CFGetTypeID(files) == CFDictionaryGetTypeID() ? CFDictionaryGetValue(files, CFSTR("folder")) : NULL;
    CFDictionaryRef names = folder ? CFDictionaryGetValue(files, CFSTR("names")) : NULL;
    if (!names || CFGetTypeID(names) != CFDictionaryGetTypeID() || !text_of(folder, g_ownFolder, sizeof g_ownFolder)
        || *g_ownFolder != '/' || !plain_path(g_ownFolder + 1)) { *g_ownFolder = 0; own_off("the list of own files is not valid"); return; }
    size_t n = (size_t)CFDictionaryGetCount(names), room = n * (sizeof(Own) + MAX_OWN_PATH + 1), at = n * sizeof(Own);
    if (n < 1 || n > MAX_OWN) { *g_ownFolder = 0; own_off("too few or too many own files"); return; }
    const void **keys = malloc(2 * n * sizeof *keys);
    Own *table = mmap(NULL, room, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    int ok = keys && table != MAP_FAILED;
    if (ok) CFDictionaryGetKeysAndValues(names, keys, keys + n);
    for (size_t i = 0; ok && i < n; i++) {
        ok = text_of(keys[i], name, sizeof name) && strspn(name, "0123456789") == strlen(name) && *name >= '1' && *name <= '9'
            && strtoll(name, NULL, 10) <= INT32_MAX && text_of(keys[n + i], path, sizeof path) && plain_path(path);
        if (!ok) break;
        table[i].id = (int32_t)strtoll(name, NULL, 10);
        table[i].path = (char *)table + at;
        int len = snprintf((char *)table + at, MAX_OWN_PATH + 1, "%s/%s", g_ownFolder, path);
        ok = len > 0 && len <= MAX_OWN_PATH;
        at += (size_t)len + 1;
    }
    free(keys);
    if (ok) {
        qsort(table, n, sizeof *table, by_id);
        for (size_t i = 1; ok && i < n; i++) ok = table[i].id != table[i - 1].id;
        ok = ok && mprotect(table, room, PROT_READ) == 0;
    }
    if (!ok) {
        if (table != MAP_FAILED) munmap(table, room);
        *g_ownFolder = 0;
        own_off("the list of own files is not valid");
        return;
    }
    g_own = table;
    g_nOwn = n;
}

/* Each is a plain file in that folder, reached without a link, and can be read from inside the sandbox. */
static void check_own_files(void) {
    if (!*g_ownFolder) return;
    int folder = open(g_ownFolder, O_RDONLY | O_DIRECTORY | O_NOFOLLOW_ANY | O_CLOEXEC);
    int ok = folder >= 0;
    char text[100] = "the folder of own files cannot be read";
    for (size_t i = 0; ok && i < g_nOwn; i++) {
        struct stat st;
        int fd = openat(folder, g_own[i].path + strlen(g_ownFolder) + 1, O_RDONLY | O_NOFOLLOW_ANY | O_NONBLOCK | O_CLOEXEC);
        ok = fd >= 0 && fstat(fd, &st) == 0 && S_ISREG(st.st_mode);
        if (fd >= 0) close(fd);
        if (!ok) snprintf(text, sizeof text, "the own file for ID %d cannot be read", g_own[i].id);
    }
    if (folder >= 0) close(folder);
    if (!ok) { *g_ownFolder = 0; own_off(text); }
}

static int take_start_file(CFDictionaryRef d) {
    char host[64], *port;
    CFTypeRef v = CFDictionaryGetValue(d, CFSTR("servers"));
    if (v && !text_of(v, g_servers, sizeof g_servers)) return 0;
    snprintf(host, sizeof host, "%s", g_servers);
    if (!(port = strchr(host, ':'))) return 0;
    *port++ = 0;
    if (strcmp(host, "127.0.0.1") || !*port || strlen(port) > 5 || strspn(port, "0123456789") != strlen(port)
        || atoi(port) < 1 || atoi(port) > 65535) return 0;
    CFArrayRef ports = CFDictionaryGetValue(d, CFSTR("ports"));
    if (!ports || CFGetTypeID(ports) != CFArrayGetTypeID() || CFArrayGetCount(ports) < 1 || CFArrayGetCount(ports) > MAX_PORTS) return 0;
    g_nPorts = 0;
    for (CFIndex i = 0; i < CFArrayGetCount(ports); i++) {
        CFNumberRef number = CFArrayGetValueAtIndex(ports, i);
        int64_t value = 0;
        if (CFGetTypeID(number) != CFNumberGetTypeID() || CFNumberIsFloatType(number) || !CFNumberGetValue(number, kCFNumberSInt64Type, &value)
            || value < 1 || value > 65535) return 0;
        g_ports[g_nPorts++] = (uint16_t)value;
    }
    CFDictionaryRef options = CFDictionaryGetValue(d, CFSTR("options"));
    if (options) {
        if (CFGetTypeID(options) != CFDictionaryGetTypeID()) return 0;
        CFTypeRef token = CFDictionaryGetValue(options, CFSTR("WEB_TOKEN"));
        if (token && !(g_token = encrypt_token(token))) return 0;
        CFMutableDictionaryRef rest = CFDictionaryCreateMutableCopy(NULL, 0, options);
        CFDictionaryRemoveValue(rest, CFSTR("WEB_TOKEN"));
        g_options = rest;
    }
    take_own_files(CFDictionaryGetValue(d, CFSTR("files")));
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

/* A launch option must never fall back to the user's preferences, even via the current application. */
static int isolated(CFStringRef key, CFStringRef app) {
    return foreign_domain(app) || (key && CFStringHasPrefix(key, CFSTR("Launch Options/")));
}

static CFPropertyListRef answer(CFStringRef key) {
    static const CFStringRef prefix = CFSTR("Launch Options/WoW/");
    static pthread_mutex_t once = PTHREAD_MUTEX_INITIALIZER;
    CFPropertyListRef r = NULL;
    if (!key || !CFStringHasPrefix(key, prefix)) return NULL;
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
    if (!text_of(key, k, sizeof k)) strcpy(k, "?");
    if (!text_of(app, a, sizeof a)) strcpy(a, "?");
    say("setting %s [%s] %s: %s", what, a, k, result);
}

static CFPropertyListRef my_CopyAppValue(CFStringRef key, CFStringRef app) {
    if (!isolated(key, app)) return CFPreferencesCopyAppValue(key, app);
    CFPropertyListRef r = foreign_domain(app) ? answer(key) : NULL;
    log_setting("read", key, app, r ? "from the launcher" : "none");
    return r;
}
static CFPropertyListRef my_CopyValue(CFStringRef key, CFStringRef app, CFStringRef user, CFStringRef host) {
    return isolated(key, app) ? NULL : CFPreferencesCopyValue(key, app, user, host);
}
static void my_SetAppValue(CFStringRef key, CFPropertyListRef value, CFStringRef app) {
    if (isolated(key, app)) log_setting("write", key, app, "dropped");
    else CFPreferencesSetAppValue(key, value, app);
}
static void my_SetValue(CFStringRef key, CFPropertyListRef value, CFStringRef app, CFStringRef user, CFStringRef host) {
    if (isolated(key, app)) log_setting("write", key, app, "dropped");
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
    const struct sockaddr_in *in = (const struct sockaddr_in *)a;          /* (the port lies at the same place in both) */
    if (a->sa_family == AF_INET) {
        for (int i = 0; atomic_load(&g_ready) && in->sin_addr.s_addr == htonl(INADDR_LOOPBACK) && i < g_nPorts; i++)
            if (in->sin_port == htons(g_ports[i])) return 1;
        inet_ntop(AF_INET, &in->sin_addr, s, sizeof s);
    } else inet_ntop(AF_INET6, &((const struct sockaddr_in6 *)a)->sin6_addr, s, sizeof s);
    say("connection to %s port %d refused%s", s, ntohs(in->sin_port), atomic_load(&g_ready) ? "" : " (not ready yet)");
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
/* names are not looked up: only 127.0.0.1 and "localhost" */
static int allowed_name(const char *host) {
    if (!host || !strcmp(host, "localhost") || !strcmp(host, "127.0.0.1")) return 1;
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

/* -- and the same once more by macOS itself, whichever way the client takes: another name for a file, a relative path, all
 * settings at once, NSUserDefaults, a call past our functions, or a service that would do it for the client. What is refused
 * here is in macOS's log ("Sandbox: ... deny", "cfprefsd: rejecting read"). Settings: only the copy's own, the general ones
 * and macOS's. cfprefsd hands a program all settings whose file it may read, so the files have to be closed as well.
 * One more rule for each of the proxy's ports is added to it, and one for the folder of own files: the client may read it like
 * any other, but change nothing in it and run nothing from it. */
static const char SANDBOX[] =
    "(version 1)(allow default)"
    "(deny network*)"
    "(allow network-outbound (remote unix-socket))"
    "(allow network-bind network-inbound (local ip \"localhost:*\") (local unix-socket))"
    "(deny network-outbound (literal \"/private/var/run/mDNSResponder\"))"
    "(deny mach-lookup (global-name \"com.apple.dnssd.service\") (global-name \"com.apple.nsurlsessiond\")"
    " (global-name-regex #\"^com\\.apple\\.WebKit\\.\") (xpc-service-name-regex #\"^com\\.apple\\.WebKit\\.\"))"
    "(deny lsopen)"
    "(deny device-microphone)(deny device-camera)"
    "(deny user-preference-read user-preference-write)"
    "(allow user-preference-read (preference-domain \"kCFPreferencesAnyApplication\") (preference-domain-prefix \"com.apple.\"))"
    "(allow user-preference-read user-preference-write (preference-domain \"" IDENTIFIER "\"))"
    "(deny file-read* file-write* (regex #\"/Library/Preferences(/|$)\"))(allow file-read-metadata (regex #\"/Library/Preferences$\"))"
    "(allow file-read* (regex #\"/Library/Preferences/(ByHost/)?(com\\.apple\\.|\\.GlobalPreferences)\") (regex #\"^/Library/Preferences(/|$)\"))"
    "(allow file-read* file-write* (regex #\"/Library/Preferences/(ByHost/)?emberkin\\.client\\.classic\\.\"))"
    "(deny file-read* file-write* (regex #\"/Library/Preferences/(ByHost/)?([Nn][Ee][Tt]\\.[Bb][Aa][Tt][Tt][Ll][Ee]|[Cc][Oo][Mm]\\.[Bb][Ll][Ii][Zz][Zz][Aa][Rr][Dd]\\.)\")"
    " (regex #\"/Library/Application Support/(Battle\\.net|Blizzard)\") (regex #\"^/Users/Shared/(Battle\\.net|Blizzard)\"))";

/* macOS calls it out of date since 10.8 and has kept it since; browsers start their parts with it. */
extern int sandbox_init(const char *profile, uint64_t flags, char **error);
static void close_sandbox(void) {
    char *error = NULL, profile[sizeof SANDBOX + MAX_PORTS * 80 + sizeof g_ownFolder + 100];
    size_t n = (size_t)snprintf(profile, sizeof profile, "%s", SANDBOX);
    for (int i = 0; i < g_nPorts; i++)
        n += (size_t)snprintf(profile + n, sizeof profile - n, "(allow network-outbound (remote tcp \"localhost:%d\"))", g_ports[i]);
    if (*g_ownFolder)                          /* (plain_path: nothing in it that a rule would read as its own) */
        n += (size_t)snprintf(profile + n, sizeof profile - n, "(deny file-write* file-map-executable process-exec* (subpath \"%s\"))", g_ownFolder);
    if (sandbox_init(profile, 0, &error)) {
        say("sandbox: %s", error ? error : "?");
        fail(EXIT_SANDBOX, "macOS did not accept the sandbox for the client");
    }
}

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

/* The whole range can be executed; only: and not written to. (The client leaves its decrypted code open for both.) */
static int runs(const void *addr, size_t n, int only) {
    mach_vm_address_t at = (mach_vm_address_t)addr, end = at + n;
    while (at < end) {
        mach_vm_address_t start = at;
        mach_vm_size_t size = 0;
        vm_region_basic_info_data_64_t info;
        mach_msg_type_number_t count = VM_REGION_BASIC_INFO_COUNT_64;
        mach_port_t object = MACH_PORT_NULL;
        if (mach_vm_region(mach_task_self(), &start, &size, VM_REGION_BASIC_INFO_64, (vm_region_info_t)&info, &count, &object) != KERN_SUCCESS
            || start > at || (info.protection & ~(only ? 0 : VM_PROT_WRITE)) != (VM_PROT_READ | VM_PROT_EXECUTE)) return 0;
        at = start + size;
    }
    return 1;
}

static int write_text(uint8_t *addr, const void *src, size_t n) {
    vm_address_t page = (vm_address_t)addr & ~(vm_address_t)(vm_page_size - 1);
    vm_size_t len = (((vm_address_t)addr + n + vm_page_size - 1) & ~(vm_address_t)(vm_page_size - 1)) - page;
    if (vm_protect(mach_task_self(), page, len, FALSE, VM_PROT_READ | VM_PROT_WRITE | VM_PROT_COPY) != KERN_SUCCESS) return 0;
    memcpy(addr, src, n);
    if (vm_protect(mach_task_self(), page, len, FALSE, VM_PROT_READ | VM_PROT_EXECUTE) != KERN_SUCCESS || !runs((void *)page, len, 1)) return 0;
    sys_icache_invalidate(addr, n);
    return memcmp(addr, src, n) == 0;
}

static int overlap(const uint8_t *a, size_t an, const uint8_t *b, size_t bn) { return a < b + bn && b < a + an; }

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
        for (size_t k = 0; k < i; k++) if (overlap(p[i].at, MAX(p[i].plen, p[i].dlen), p[k].at, MAX(p[k].plen, p[k].dlen))) {
            snprintf(text, sizeof text, "%s: lies over %s", p[i].name, p[k].name);
            fail(EXIT_DATA, text);
        }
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
    int seen;                      /* a search found it, at off */
    int twice;                     /* one found it at another place too, then or later */
    int done;                      /* changed */
} Site;

enum { SITE_CERTBUNDLE, SITE_SEED, SITE_CERTCHECK, NSITE };
static Site g_site[NSITE] = { { .name = "certificate bundle" }, { .name = "seed" }, { .name = "certificate name" } };

/* In a whole run a place may be found at one address only. (The seed's is found again after the change: what is
 * searched for is not what is changed.) */
static void site_hit(Site *s, size_t off, const void *newb, size_t len) {
    if (s->seen) { if (s->off != off) s->twice = 1; return; }
    s->seen = 1;
    s->off = off;
    s->len = len;
    memcpy(s->oldb, g_copy + off, len);
    memcpy(s->newb, newb, len);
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
            if (g_site[SITE_CERTCHECK].done && g_site[SITE_CERTCHECK].off == (j + 1) * 4) break;       /* ours, changed */
            if (!is_bl(W(j)) || (m & 0xFFFFFFE0u) != 0xAA0003E0u || (t & 0xFFF8001Fu) != 0x37000000u) continue;
            cond_target(t, PC(j + 2), &ok);
            if (ok > PC(i)) { uint32_t yes = 0xD2800020u; site_hit(&g_site[SITE_CERTCHECK], (j + 1) * 4, &yes, 4); }
            break;
        }
    }
}

/* ================================================================== OWN FILES
 * The client can load a file from the disk ("[Loose file]") instead of its own data, but does so for few. It asks for
 * that with bit 0 of a flag, when it opens a file by its ID and when it opens one by its name, and finds the path in a table.
 * As the Arctium Launcher does on Windows (ModLoader.cs; LoadByFileId, LoadByFilePath, CustomFileIdHook):
 *   - both ask for it always: the branch past it becomes a nop
 *   - the function that looks an ID up in the client's table looks into ours first
 * One more, which has no counterpart there: the function that reads a whole file by its ID asks the same way. The client
 * reads its textures anew with it after a change of the graphics settings; ours would then get the content of its own.
 * A file that cannot be opened then still comes from the client's data. */
enum { OWN_LOOKUP, OWN_BY_ID, OWN_BY_NAME, OWN_WHOLE, NOWN };
static Site g_ownSite[NOWN] = { { .name = "lookup of own files" }, { .name = "own files by ID" }, { .name = "own files by name" }, { .name = "whole own files by ID" } };
__attribute__((used)) static uint64_t g_lookupBack;      /* the client's function, behind the instructions we replace */

__attribute__((used)) static const char *own_file(int32_t id) {
    size_t lo = 0, hi = g_nOwn;
    while (lo < hi) {
        size_t mid = (lo + hi) / 2;
        if (g_own[mid].id < id) lo = mid + 1; else hi = mid;
    }
    if (lo == g_nOwn || g_own[lo].id != id) return NULL;
    atomic_fetch_add_explicit(&g_ownAsked, 1, memory_order_relaxed);
    return g_own[lo].path;
}

/* const char *(the client's table, ID): ours, or what the client's function says. Its first four instructions are ours to
 * run, the rest is where it was. */
__attribute__((naked, used)) static const char *own_lookup(void *table, int32_t id) {
    __asm__ volatile(
        "adrp x16, _g_ownOn@PAGE\n ldr w16, [x16, _g_ownOn@PAGEOFF]\n cbz w16, 1f\n"
        "stp x29, x30, [sp, #-0x20]!\n mov x29, sp\n stp x0, x1, [sp, #0x10]\n"
        "mov w0, w1\n bl _own_file\n mov x16, x0\n"
        "ldp x0, x1, [sp, #0x10]\n ldp x29, x30, [sp], #0x20\n"
        "cbz x16, 1f\n mov x0, x16\n ret\n"
        "1: stp x22, x21, [sp, #-0x30]!\n stp x20, x19, [sp, #0x10]\n stp x29, x30, [sp, #0x20]\n add x29, sp, #0x20\n"
        "adrp x16, _g_lookupBack@PAGE\n ldr x16, [x16, _g_lookupBack@PAGEOFF]\n br x16");
}

/* ldr x0,[page of an adrp before it] : 1 and the address */
static int load_x0(size_t i, uint64_t *a) {
    uint32_t p = W(i), l = W(i + 1);
    if ((p & 0x9F000000u) != 0x90000000u || (l & 0xFFC0001Fu) != 0xF9400000u || ((l >> 5) & 31) != (p & 31)) return 0;
    int64_t imm = sx(((p >> 29) & 3) | (((p >> 5) & 0x7FFFF) << 2), 21);
    *a = (PC(i) & ~0xFFFULL) + (uint64_t)(imm << 12) + ((l >> 10) & 0xFFF) * 8;
    return 1;
}
/* tbz wF,#0,<forward> : 1 and the target */
static int skips(size_t i, uint64_t *t) { return (W(i) & 0xFFF80000u) == 0x36000000u && cond_target(W(i), PC(i), t) && *t > PC(i); }

/* The function that looks an ID up: (table, ID) -> path. Its beginning, then the bucket of the ID, a signed number of 32 bits,
 * by MurmurHash3's last step: ldr x8,[table,#0x130] ; cbz ; sxtw x9,<ID> ; eor x9,x9,x9,lsr #33 ; mov x10,#0xff51afd7ed558ccd */
static int is_lookup(size_t i, size_t n) {
    static const uint32_t start[] = { 0xA9BD57F6, 0xA9014FF4, 0xA9027BFD, 0x910083FD, 0xAA0103F4, 0xAA0003F5 };
    static const uint32_t bucket[] = { 0x93407E89, 0xCA498529, 0xD29199AA, 0xF2BDAAAA, 0xF2D5FAEA, 0xF2FFEA2A };
    if (i + 40 >= n) return 0;
    for (size_t k = 0; k < 6; k++) if (W(i + k) != start[k]) return 0;
    for (size_t k = i + 6; k + 8 < i + 40; k++) if (W(k) == 0xF9409AA8 && (W(k + 1) & 0xFF00001Fu) == 0xB4000008u) {
        size_t same = 0;
        while (same < 6 && W(k + 2 + same) == bucket[same]) same++;
        return same == 6;
    }
    return 0;
}

/* NULL when each of them is there once and all belong together, else what is wrong. */
static const char *find_own_sites(size_t n) {
    static const uint32_t nop = 0xD503201F;
    static char text[100];
    size_t at[NOWN], count[NOWN] = { 0 };
    uint64_t t, t2, a, table[NOWN] = { 0 }, called = 0, calledToo = 0;
    for (size_t i = 0; i + 40 < n; i++) {
        uint32_t w = W(i);
        if (w == 0xA9BD57F6 && is_lookup(i, n)) { count[OWN_LOOKUP]++; at[OWN_LOOKUP] = i; }
        if (!skips(i, &t)) continue;
        /* open by ID: tbz w2,#0,<past it> ; ldr x0,<table> ; bl <lookup> ; cmp x0,#0 ; csel xP,xzr,x0,eq ; cbz xP */
        if ((w & 31) == 2 && load_x0(i + 1, &a) && (W(i + 3) & 0xFC000000u) == 0x94000000u && W(i + 4) == 0xF100001F
            && (W(i + 5) & 0xFFFFFFE0u) == 0x9A8003E0u && (W(i + 6) & 0xFF00001Fu) == (0xB4000000u | (W(i + 5) & 31))) {
            count[OWN_BY_ID]++; at[OWN_BY_ID] = i; table[OWN_BY_ID] = a;
            called = PC(i + 3) + (uint64_t)(sx(W(i + 3) & 0x03FFFFFF, 26) * 4);
        }
        /* read whole by ID: tbz wF,#0,<past it> ; ldr x0,<table> ; bl <lookup> ; cmp x0,#0 ; csel x0,xzr,x0,eq, and then by the
         * hash of its name: cmp xN,#0 ; ccmp x0,#0,#0,ne ; b.ne */
        if ((w & 31) != 2 && load_x0(i + 1, &a) && (W(i + 3) & 0xFC000000u) == 0x94000000u && W(i + 4) == 0xF100001F && W(i + 5) == 0x9A8003E0
            && (W(i + 6) & 0xFFFFFC1Fu) == 0xF100001Fu && W(i + 7) == 0xFA401800 && (W(i + 8) & 0xFF00001Fu) == 0x54000001u) {
            count[OWN_WHOLE]++; at[OWN_WHOLE] = i; table[OWN_WHOLE] = a;
            calledToo = PC(i + 3) + (uint64_t)(sx(W(i + 3) & 0x03FFFFFF, 26) * 4);
        }
        /* open by name: tbz wF,#0,<past it> ; str wzr,[sp,#o] ; ldr x0,<table> ; cbz x0,<past it> ; add x2,sp,#o ;
         * mov x1,<hash of the name> ; bl ; cbz x0,<past it> ; mov xP,x0 (the one that reads a whole file goes on otherwise) */
        uint32_t o = (W(i + 1) >> 10) & 0xFFF;
        if ((W(i + 1) & 0xFFC003FFu) == 0xB90003FFu && load_x0(i + 2, &a) && (W(i + 4) & 0xFF00001Fu) == 0xB4000000u && cond_target(W(i + 4), PC(i + 4), &t2) && t2 == t
            && W(i + 5) == (0x910003E2u | (o * 4) << 10) && (W(i + 6) & 0xFFE0FFFFu) == 0xAA0003E1u && (W(i + 7) & 0xFC000000u) == 0x94000000u
            && (W(i + 8) & 0xFF00001Fu) == 0xB4000000u && cond_target(W(i + 8), PC(i + 8), &t2) && t2 == t && (W(i + 9) & 0xFFFFFFE0u) == 0xAA0003E0u) {
            count[OWN_BY_NAME]++; at[OWN_BY_NAME] = i; table[OWN_BY_NAME] = a;
        }
    }
    for (int i = 0; i < NOWN; i++) if (count[i] != 1) {
        snprintf(text, sizeof text, "%s: found %zu times instead of once", g_ownSite[i].name, count[i]);
        return text;
    }
    if (called != PC(at[OWN_LOOKUP]) || calledToo != called || table[OWN_BY_ID] != table[OWN_BY_NAME] || table[OWN_WHOLE] != table[OWN_BY_ID]) return "the places for own files do not belong together";
    struct { uint32_t code[2]; uint64_t to; } jump = { { 0x58000050, 0xD61F0200 }, (uint64_t)(uintptr_t)own_lookup };       /* ldr x16,<to> ; br x16 */
    for (int i = 0; i < NOWN; i++) { g_ownSite[i].seen = 0; site_hit(&g_ownSite[i], at[i] * 4, i == OWN_LOOKUP ? (const void *)&jump : &nop, i == OWN_LOOKUP ? sizeof jump : 4); }
    g_lookupBack = (uint64_t)(uintptr_t)(g_text + at[OWN_LOOKUP] * 4 + sizeof jump);
    return NULL;
}

/* ================================================================== waiting for the decryption, then the code */
#define NSAMPLE 256
static size_t g_sampleOff[NSAMPLE];
static uint8_t (*g_sample)[4096];
#define MAX_THREADS 1024
static thread_act_t g_stopped[MAX_THREADS];
static unsigned g_nStopped;

/* A thread that ended by itself in the meantime runs nothing any more. */
static int thread_gone(thread_act_t t, kern_return_t said) {
    mach_port_type_t type = 0;
    return said == KERN_TERMINATED || (mach_port_type(mach_task_self(), t, &type) == KERN_SUCCESS && (type & MACH_PORT_TYPE_DEAD_NAME));
}

/* Stops all other threads. One can begin while the others are being stopped, so the list is read again until it holds nobody
 * new. NULL, or what went wrong: then nobody may go on. */
static const char *stop_others(void) {
    thread_act_t self = pthread_mach_thread_np(pthread_self());
    for (int pass = 0; pass < 50; pass++) {
        thread_act_array_t list = NULL;
        mach_msg_type_number_t n = 0;
        const char *bad = NULL;
        int fresh = 0;
        if (task_threads(mach_task_self(), &list, &n) != KERN_SUCCESS) return "the client's threads could not be listed";
        for (mach_msg_type_number_t i = 0; i < n; i++) {
            int known = list[i] == self;
            for (unsigned k = 0; k < g_nStopped && !known; k++) known = g_stopped[k] == list[i];
            if (!known && !bad) {
                kern_return_t said = g_nStopped < MAX_THREADS ? thread_suspend(list[i]) : KERN_NO_SPACE;
                if (said == KERN_SUCCESS) { g_stopped[g_nStopped++] = list[i]; fresh = 1; continue; }     /* (keeps the right to it) */
                if (!thread_gone(list[i], said)) bad = "a thread of the client could not be stopped";
            }
            mach_port_deallocate(mach_task_self(), list[i]);
        }
        vm_deallocate(mach_task_self(), (vm_address_t)list, n * sizeof *list);
        if (bad) return bad;
        if (!fresh) return NULL;
    }
    return "the client keeps starting threads";
}

static const char *resume_others(void) {
    const char *bad = NULL;
    for (unsigned i = 0; i < g_nStopped; i++) {
        kern_return_t said = thread_resume(g_stopped[i]);
        if (said != KERN_SUCCESS && !thread_gone(g_stopped[i], said)) bad = "a thread of the client could not be resumed";
        mach_port_deallocate(mach_task_self(), g_stopped[i]);
    }
    g_nStopped = 0;
    return bad;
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

/* What must never be: found more than once, one place over another, a changed place that is not as we left it. */
static void check_sites(void) {
    char text[200];
    for (int i = 0; i < NSITE; i++) {
        const Site *s = &g_site[i];
        if (s->twice) { snprintf(text, sizeof text, "%s: found more than once", s->name); fail(EXIT_CODE, text); }
        if (s->done && !bytes_at(s, s->newb)) { snprintf(text, sizeof text, "%s: the client changed it back", s->name); fail(EXIT_CODE, text); }
        for (int k = 0; k < i; k++) if (s->seen && g_site[k].seen && overlap(g_text + s->off, s->len, g_text + g_site[k].off, g_site[k].len)) {
            snprintf(text, sizeof text, "%s: lies over %s", s->name, g_site[k].name);
            fail(EXIT_CODE, text);
        }
    }
}

/* The number of changed places; changes those that are found and whose page the client has finished. Other threads are stopped. */
static int apply_sites(void) {
    int done = 0;
    check_sites();
    for (int i = 0; i < NSITE; i++) {
        Site *s = &g_site[i];
        if (s->seen && !s->done && bytes_at(s, s->oldb) && runs(g_text + s->off, s->len, 0)) {
            char text[200];
            snprintf(text, sizeof text, "%s: could not be written", s->name);
            if (!write_text(g_text + s->off, s->newb, s->len)) fail(EXIT_CODE, text);
            s->done = 1;
        }
        done += s->done;
    }
    return done;
}

/* A stopped thread is about to run what is changed here. */
static int thread_at(const uint8_t *at, size_t len) {
    for (unsigned i = 0; i < g_nStopped; i++) {
        arm_thread_state64_t state;
        mach_msg_type_number_t n = ARM_THREAD_STATE64_COUNT;
        kern_return_t said = thread_get_state(g_stopped[i], ARM_THREAD_STATE64, (thread_state_t)&state, &n);
        if (said != KERN_SUCCESS) { if (thread_gone(g_stopped[i], said)) continue; return 1; }
        uint64_t pc = arm_thread_state64_get_pc(state), from = (uint64_t)(uintptr_t)at;
        if (pc >= from && pc < from + len) return 1;
    }
    return 0;
}

/* The places for own files, all or none, in the code that search() has just read and that has come to rest; the other
 * threads are stopped. 0: try again, a thread is in the way. */
static int change_own_sites(void) {
    const char *bad;
    char text[200];
    if (!*g_ownFolder) return 1;
    if ((bad = find_own_sites(g_textSize / 4))) { own_off(bad); return 1; }
    for (int i = 0; i < NOWN; i++) {
        const Site *s = &g_ownSite[i];
        int lies = 0;
        for (int k = 0; k < NSITE; k++) lies |= overlap(g_text + s->off, s->len, g_text + g_site[k].off, g_site[k].len);
        if (lies || !bytes_at(s, s->oldb) || !runs(g_text + s->off, s->len, 0)) {
            snprintf(text, sizeof text, "%s: could not be changed", s->name);
            own_off(text);
            return 1;
        }
    }
    if (thread_at(g_text + g_ownSite[OWN_LOOKUP].off, g_ownSite[OWN_LOOKUP].len)) return 0;
    for (int i = 0; i < NOWN; i++) if (!write_text(g_text + g_ownSite[i].off, g_ownSite[i].newb, g_ownSite[i].len)) {
        for (int k = i; k >= 0; k--) {
            const Site *s = &g_ownSite[k];
            if (bytes_at(s, s->oldb) && runs(g_text + s->off, s->len, 0)) continue;
            snprintf(text, sizeof text, "%s: could not be put back", s->name);
            if (!write_text(g_text + s->off, s->oldb, s->len)) fail(EXIT_CODE, text);
        }
        snprintf(text, sizeof text, "%s: could not be written", g_ownSite[i].name);
        own_off(text);
        return 1;
    }
    for (int i = 0; i < NOWN; i++) g_ownSite[i].done = 1;
    atomic_store(&g_ownOn, 1);
    return 1;
}

/* Later: if one of them is not as we left it, the client goes on with its own files alone (own_lookup looks at g_ownOn). */
static void check_own_sites(void) {
    for (int i = 0; i < NOWN && atomic_load(&g_ownOn); i++) if (!bytes_at(&g_ownSite[i], g_ownSite[i].newb)) {
        char text[200];
        snprintf(text, sizeof text, "%s: the client changed it back", g_ownSite[i].name);
        own_off(text);
        status("ready", 0, "");
    }
}

static int search(void) {
    size_t n = g_textSize / 4;
    if (!safe_read(g_text, g_copy, g_textSize)) return 0;
    find_certbundle(n);
    find_seed(n, g_sigSlot);
    find_certcheck(n);
    return 1;
}

static uint64_t fingerprint(void) {
    uint64_t h = 0xCBF29CE484222325ULL, w;
    for (size_t i = 0; i + 8 <= g_textSize; i += 8) { memcpy(&w, g_copy + i, 8); h = (h ^ w) * 0x100000001B3ULL; h ^= h >> 29; }
    return h;
}

/* The pages change in more than one pass, and a place matches only once its code is decrypted: search until every place is
 * changed and two searches in a row have read the same code. Then come the places for own files, in the same stop. Nothing may
 * allocate while the client is stopped. */
static void change_code(double seconds) {
    double start = now();
    uint64_t last = 0;
    for (;;) {
        const char *bad = stop_others();
        if (bad) fail(EXIT_CODE, bad);
        int before = 0, done = 0, rests, late = now() - start > seconds;
        uint64_t code = 0;
        for (int i = 0; i < NSITE; i++) before += g_site[i].done;
        if (search()) {
            done = apply_sites();
            if (before == NSITE) code = fingerprint() | 1;
        }
        rests = done == NSITE && code && code == last;
        if (rests && !change_own_sites()) {
            if (late) own_off("lookup of own files: always in use"); else rests = 0;
        }
        if ((bad = resume_others())) fail(EXIT_CODE, bad);
        if (rests) return;
        last = code;
        if (late) {
            char text[200] = "the client's code does not come to rest";
            for (int i = 0; i < NSITE; i++) if (!g_site[i].done) {
                snprintf(text, sizeof text, "%s: %s", g_site[i].name, g_site[i].seen ? "could not be changed" : "found 0 times instead of once");
                break;
            }
            fail(EXIT_CODE, text);
        }
        usleep(20000);
    }
}

static void *watch(void *arg) {
    (void)arg;
    while (!decrypted()) {
        if (now() - g_t0 > 60) fail(EXIT_DECRYPT, "the client did not decrypt its code within 60 seconds");
        usleep(1000);
    }
    change_code(10);
    free(g_sample);
    no_microphone();
    check_sites();
    if (*g_ownWhy) {        /* wanted and not possible: the launcher tells the proxy, which asks at the login, so that comes first */
        status("ready", 0, "");
        usleep(1500000);
    }
    atomic_store(&g_ready, 1);
    if (atomic_load(&g_ownOn)) say("%zu own files", g_nOwn);
    say("%d places in the code changed; connections allowed", NSITE);
    status("ready", 0, "");

    /* Code that is decrypted later would show here. (Reading needs no stop.) */
    static const unsigned pauses[] = { 500, 2000, 5000, 15000 };
    for (size_t k = 0; k < sizeof pauses / sizeof *pauses; k++) {
        usleep(pauses[k] * 1000);
        if (search()) check_sites();
        check_own_sites();
    }
    if (atomic_load(&g_ownOn)) say("own files asked for %u times until now", atomic_load(&g_ownAsked));
    free(g_copy);
    return NULL;
}

/* ================================================================== the start */
#ifndef EMBERKINPATCH_TEST         /* (tests include this file and call its parts) */
__attribute__((constructor))
#endif
static void emberkinpatch_init(void) {
    g_t0 = now();
    const char *path = getenv("EMBERKIN_CLIENT_START");
    /* Until the orders in it are accepted (they are ours, and deleted), it is just some folder: nothing is written there. */
    int folder = start_folder(path);
    CFDictionaryRef start = folder >= 0 ? read_start_file(folder) : NULL;
    if (start) g_log = openat(g_folder = folder, "client.log", O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
    unsetenv("EMBERKIN_CLIENT_START");
    if (!start || !take_start_file(start)) {
        if (!path) CFUserNotificationDisplayNotice(20, kCFUserNotificationNoteAlertLevel, NULL, NULL, NULL, CFSTR("Emberkin"),
            CFSTR("Please start the game from Emberkin.\nBitte das Spiel aus Emberkin starten."), NULL);
        fail(EXIT_START, path ? "the start file is missing or not valid" : "not started by Emberkin");
    }
    CFRelease(start);
    close_sandbox();
    check_own_files();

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
