/* Parts of emberkinpatch.c, called one by one: no client needed. test_client.py builds and runs it. argv[1]: a folder. */
#include <mach/mach.h>
#include <mach/mach_vm.h>
#include <pthread.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

/* What macOS answers can be made to fail here, from the n-th call on (-1: never). */
static int g_protectFails = -1, g_protectLies = -1, g_suspendFails = -1, g_resumeFails = -1, g_listFails = -1, g_breeds, g_restless;
static int now_fails(int *n) { return *n >= 0 && (*n == 0 || (*n)-- == 0); }
static int g_open, g_closed;            /* the client leaves its code open for writing, which macOS lets no new program do */
static vm_address_t g_shut[8];
static kern_return_t fake_protect(vm_map_t t, vm_address_t a, vm_size_t n, boolean_t max, vm_prot_t p) {
    if (now_fails(&g_protectFails)) return KERN_PROTECTION_FAILURE;
    if (g_open && p == (VM_PROT_READ | VM_PROT_EXECUTE)) g_shut[g_closed++ % 8] = a;
    return now_fails(&g_protectLies) ? KERN_SUCCESS : vm_protect(t, a, n, max, p);
}
static void *idle(void *x) { for (;;) usleep(1000); return x; }
static kern_return_t fake_suspend(thread_act_t t) {
    pthread_t more;
    if (now_fails(&g_suspendFails)) return KERN_FAILURE;
    if (g_breeds) pthread_create(&more, NULL, idle, NULL);
    return thread_suspend(t);
}
static kern_return_t fake_resume(thread_act_t t) { return now_fails(&g_resumeFails) ? KERN_FAILURE : thread_resume(t); }
static kern_return_t fake_threads(task_t t, thread_act_array_t *list, mach_msg_type_number_t *n) {
    return now_fails(&g_listFails) ? KERN_RESOURCE_SHORTAGE : task_threads(t, list, n);
}
static kern_return_t fake_read(vm_map_t t, vm_address_t a, vm_size_t n, vm_address_t to, vm_size_t *got) {
    kern_return_t said = vm_read_overwrite(t, a, n, to, got);
    if (g_restless && n > 4096) *(int *)(to + n - 8) = g_restless++;                     /* code that never comes to rest */
    return said;
}
static kern_return_t fake_region(vm_map_t t, mach_vm_address_t *a, mach_vm_size_t *n, vm_region_flavor_t f, vm_region_info_t info, mach_msg_type_number_t *c, mach_port_t *o) {
    mach_vm_address_t asked = *a;
    kern_return_t said = mach_vm_region(t, a, n, f, info, c, o);
    int shut = !g_open;
    for (int i = 0; i < 8; i++) shut |= g_shut[i] && asked == g_shut[i];
    if (!shut) ((vm_region_basic_info_64_t)info)->protection |= VM_PROT_WRITE;
    return said;
}
#define vm_protect fake_protect
#define mach_vm_region fake_region
#define thread_suspend fake_suspend
#define thread_resume fake_resume
#define task_threads fake_threads
#define vm_read_overwrite fake_read
#include "../emberkinpatch.c"

static int g_bad;
#define CHECK(x) do { if (!(x)) { g_bad++; printf("line %d: %s\n", __LINE__, #x); } } while (0)

/* Runs f in a process of its own: 1 when it ends with this code and says this (NULL: f comes back). */
static int ends(void (*f)(void), int code, const char *words) {
    int p[2], how = 0;
    char said[8192];
    size_t n = 0;
    pipe(p);
    fflush(stdout);
    pid_t pid = fork();
    if (!pid) { dup2(p[1], 2); alarm(20); f(); _exit(words ? 0 : code); }
    close(p[1]);
    for (ssize_t got; n < sizeof said - 1 && (got = read(p[0], said + n, sizeof said - 1 - n)) > 0;) n += (size_t)got;
    said[n] = 0;
    close(p[0]);
    waitpid(pid, &how, 0);
    if (WIFEXITED(how) && WEXITSTATUS(how) == code && (!words || strstr(said, words))) return 1;
    printf("wanted %d %s, got %#x %s\n", code, words ? words : "", how, said);
    return 0;
}

static void put_file(const char *path, const char *body, int mode) {
    char text[2048];
    int n = snprintf(text, sizeof text, "<?xml version=\"1.0\"?><plist version=\"1.0\"><dict>%s</dict></plist>", body);
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    CHECK(write(fd, text, (size_t)n) == n);
    fchmod(fd, (mode_t)mode);
    close(fd);
}

#define OURS "<key>emberkin</key><string>start-1</string>"

static void test_start_file(const char *root) {
    char folder[900], path[1024], other[1024], link_[1024];
    snprintf(folder, sizeof folder, "%s/start-1", root);
    snprintf(path, sizeof path, "%s/start.plist", folder);
    snprintf(other, sizeof other, "%s/other", root);
    snprintf(link_, sizeof link_, "%s/start-link", root);
    CHECK(start_folder(path) == -1 && start_folder(NULL) == -1);
    mkdir(folder, 0755);
    CHECK(start_folder(path) == -1);                    /* others may look into it */
    chmod(folder, 0700);
    CHECK(start_folder("start-1/start.plist") == -1 && start_folder(other) == -1);
    symlink(folder, link_);
    snprintf(other, sizeof other, "%s/start.plist", link_);
    CHECK(start_folder(other) == -1);                   /* a link in its place */
    snprintf(other, sizeof other, "%s/link/start-1/start.plist", root);
    snprintf(link_, sizeof link_, "%s/link", root);
    symlink(root, link_);
    CHECK(start_folder(other) == -1);                   /* a link on the way */
    int at = start_folder(path);
    CHECK(at >= 0);
    CHECK(!read_start_file(at));

    /* what is not ours is neither used nor deleted */
    put_file(path, OURS, 0644);
    CHECK(!read_start_file(at) && access(path, F_OK) == 0);
    static const char *const foreign[] = { "", "<key>", "<key>emberkin</key><string>start-2</string>", "<key>servers</key><string>127.0.0.1:81</string>" };
    for (size_t i = 0; i < sizeof foreign / sizeof *foreign; i++) {
        put_file(path, foreign[i], 0600);
        CHECK(!read_start_file(at) && access(path, F_OK) == 0);
    }
    snprintf(other, sizeof other, "%s/other", root);
    unlink(path);
    put_file(other, OURS, 0600);
    symlink(other, path);
    CHECK(!read_start_file(at) && access(other, F_OK) == 0);
    unlink(path);
    link(other, path);                                  /* a second name of another file */
    CHECK(!read_start_file(at) && access(path, F_OK) == 0);
    unlink(path);
    mkfifo(path, 0600);
    CHECK(!read_start_file(at));                        /* (and does not wait) */
    unlink(path);
    put_file(path, OURS, 0600);
    chmod(folder, 0500);
    CHECK(!read_start_file(at) && access(path, F_OK) == 0);          /* it could be read a second time */
    chmod(folder, 0700);

    static const char *const bad[] = { "<key>servers</key><string>example.com:80</string>", "<key>servers</key><string>127.0.0.1</string>",
        "<key>servers</key><string>192.0.2.1:80</string>", "<key>hosts</key><array><string>192.0.2.1</string></array>",
        "<key>servers</key><string>127.0.0.1:0</string>", "<key>servers</key><string>127.0.0.1:65536</string>",
        "<key>servers</key><string>127.0.0.1:80/x</string>", "<key>hosts</key><array><string>example.com</string></array>",
        "<key>options</key><string>x</string>", "<key>options</key><dict><key>WEB_TOKEN</key><integer>1</integer></dict>" };
    char body[1500];
    for (size_t i = 0; i < sizeof bad / sizeof *bad; i++) {
        snprintf(body, sizeof body, OURS "%s", bad[i]);
        put_file(path, body, 0600);
        CFDictionaryRef d = read_start_file(at);
        CHECK(access(path, F_OK) != 0);                 /* ours: gone, whatever was in it */
        CHECK(d && !take_start_file(d));
    }
    put_file(path, OURS "<key>servers</key><string>127.0.0.1:81</string><key>options</key><dict><key>WEB_TOKEN</key><string>made-up</string>"
        "<key>GAME_ACCOUNT</key><string>WoW1</string></dict>", 0600);
    CFDictionaryRef d = read_start_file(at);
    CHECK(d && take_start_file(d));
    CHECK(!strcmp(g_servers, "127.0.0.1:81") && g_nHosts == 1);

    g_folder = at;
    snprintf(path, sizeof path, "%s/status.json", folder);
    status("ready", 0, "");
    CHECK(access(path, F_OK) == 0);
    g_folder = -1;
}

/* what the client does with WEB_TOKEN */
static int decrypts_to(CFDataRef d, const char *want) {
    static const uint8_t entropy[16] = { 0xC8, 0x76, 0xF4, 0xAE, 0x4C, 0x95, 0x2E, 0xFE, 0xF2, 0xFA, 0x0F, 0x54, 0x19, 0xC0, 0x9C, 0x43 };
    char user[256] = "";
    uint8_t secret[16], key[16], out[2048];
    size_t n = 0;
    CFStringGetCString(NSUserName(), user, sizeof user, kCFStringEncodingUTF8);
    for (size_t i = 0, len = strlen(user); i < 16; i++) secret[i] = entropy[i] ^ (i < len ? (uint8_t)user[i] : 0);
    CCKeyDerivationPBKDF(kCCPBKDF2, (const char *)secret, 16, (const uint8_t *)"someSalt", 8, kCCPRFHmacAlgSHA1, 1000, key, 16);
    return CCCrypt(kCCDecrypt, kCCAlgorithmAES, kCCOptionPKCS7Padding, key, 16, NULL, CFDataGetBytePtr(d), (size_t)CFDataGetLength(d), out, sizeof out, &n) == 0
        && n == strlen(want) && !memcmp(out, want, n);
}

static void test_settings(void) {
    CFStringRef battlenet[] = { CFSTR("net.battle"), CFSTR("net.battle.app"), CFSTR("NET.Battle"), CFSTR(OWN_DOMAIN), CFSTR("com.blizzard.worldofwarcraft") };
    CFStringRef word = CFSTR("Launch Options/WoW/WEB_TOKEN"), account = CFSTR("Launch Options/WoW/GAME_ACCOUNT");
    for (size_t i = 0; i < sizeof battlenet / sizeof *battlenet; i++) {
        CHECK(foreign_domain(battlenet[i]));
        CHECK(!my_CopyAppValue(CFSTR("Launch Options/WoW/REGION"), battlenet[i]));      /* never the real one */
        CHECK(!my_CopyAppValue(CFSTR("Client/Anything"), battlenet[i]));
        CHECK(!my_CopyValue(word, battlenet[i], kCFPreferencesCurrentUser, kCFPreferencesAnyHost));
        my_SetAppValue(account, CFSTR("dropped"), battlenet[i]);
    }
    CHECK(!foreign_domain(kCFPreferencesCurrentApplication) && !foreign_domain(kCFPreferencesAnyApplication) && !foreign_domain(CFSTR("com.apple.Metal")));
    CHECK(isolated(word, kCFPreferencesCurrentApplication) && isolated(account, kCFPreferencesAnyApplication));
    CHECK(!isolated(CFSTR("Client/Anything"), kCFPreferencesCurrentApplication));
    CHECK(!my_CopyAppValue(word, CFSTR("emberkin.test")));
    CFStringRef a = my_CopyAppValue(account, CFSTR(OWN_DOMAIN));
    CHECK(a && CFEqual(a, CFSTR("WoW1")));
    CFDataRef first = my_CopyAppValue(word, CFSTR(OWN_DOMAIN));
    CHECK(first && CFGetTypeID(first) == CFDataGetTypeID() && decrypts_to(first, "made-up"));
    CHECK(!my_CopyAppValue(word, CFSTR(OWN_DOMAIN)));                                   /* once */
    CHECK(foreign_path("/Users/x/Library/Preferences/net.battle.plist") && foreign_path("/users/x/library/application support/battle.net/x"));
    CHECK(!foreign_path("/Users/x/Games/World of Warcraft/Data/data/shmem") && !foreign_path(NULL));
    errno = 0;
    CHECK(my_open("/nowhere/Library/Preferences/net.battle.plist", O_RDONLY) == -1 && errno == ENOENT);
}

static void test_network(void) {
    struct sockaddr_in in = { .sin_family = AF_INET, .sin_port = htons(1) };
    struct sockaddr_in6 six = { .sin6_family = AF_INET6, .sin6_addr = IN6ADDR_LOOPBACK_INIT };
    parse_host("127.0.0.1", &in.sin_addr);
    CHECK(!allowed((struct sockaddr *)&in));            /* not before every change is in place */
    atomic_store(&g_ready, 1);
    CHECK(allowed((struct sockaddr *)&in));
    CHECK(!allowed((struct sockaddr *)&six));
    parse_host("192.0.2.1", &in.sin_addr);
    CHECK(!allowed((struct sockaddr *)&in));
    CHECK(my_connect(-1, (struct sockaddr *)&in, sizeof in) == -1 && errno == ECONNREFUSED);
    CHECK(allowed_name("127.0.0.1") && allowed_name("localhost") && !allowed_name("192.0.2.1") && !allowed_name("eu.battle.net"));
    struct addrinfo *r;
    CHECK(my_getaddrinfo("eu.battle.net", "80", NULL, &r) == EAI_NONAME && !r);
}

/* A made-up client: code that runs only, with the three places in it, and data behind it. */
enum { WORDS = 16384 };
static uint32_t *g_code;
static uint8_t *g_data;

static void writable(int yes) { mprotect(g_code, WORDS * 4 + 16384, yes ? PROT_READ | PROT_WRITE : PROT_READ | PROT_EXEC); }

static void certbundle_at(size_t i) {
    g_code[i] = 0x52800000u | 0x8505u << 5 | 1; g_code[i + 1] = 0x72A00000u | 0x14u << 5 | 1;
    g_code[i + 3] = 0x94000010; g_code[i + 4] = 0x34000000u | 9u << 5;                  /* bl ; cbz w0,+9 */
}
static void seed_at(size_t i, uint32_t distance) {
    g_code[i] = 0x52800000u | 0x6f57u << 5 | 8; g_code[i + 1] = 0x72A00000u | 0x57u << 5 | 8;
    g_code[i + 2] = 0xB9000000u | 4u << 10 | 19u << 5 | 8;                              /* str w8,[x19,#16] */
    g_code[i + 3] = 0x10000000u | distance << 5 | 9;                                    /* adr x9, +distance words */
    g_code[i + 4] = 0xF9000000u | 4u << 10 | 19u << 5 | 9;                              /* str x9,[x19,#32] */
}
static void certcheck_at(size_t i) {
    uint64_t pc = PC(i + 10), s = (uint64_t)(uintptr_t)(g_data + 40);
    g_code[i] = 0x94000010; g_code[i + 1] = 0xAA0003F4; g_code[i + 2] = 0x37000000u | 40u << 5;     /* bl ; mov x20,x0 ; tbnz w0,#0,+40 */
    g_code[i + 10] = enc_adrp(pc, s, 1); g_code[i + 11] = 0x91000021u | (uint32_t)(s & 0xFFF) << 10;
}

static void make_client(void) {
    g_code = mmap(NULL, WORDS * 4 + 16384, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    g_data = (uint8_t *)(g_code + WORDS);
    g_text = (uint8_t *)g_code;
    g_textAddr = g_sigSlot = (uint64_t)(uintptr_t)g_code;
    g_textSize = WORDS * 4;
    g_copy = malloc(g_textSize);
    g_dataLo = g_data; g_dataHi = g_data + 16384;
    for (size_t i = 0; i < WORDS; i++) g_code[i] = 0xD503201F;                          /* nop */
    strcpy((char *)g_data + 40, "Could not validate common name. ");
    strcpy((char *)g_data + 200, "first");
    strcpy((char *)g_data + 210, "second");
    certbundle_at(100);
    seed_at(200, 97);
    certcheck_at(600);
    writable(0);
}

static void change(void) { change_code(0.3); }
static void change_all(void) {
    change();
    for (int i = 0; i < NSITE; i++) if (!g_site[i].done || !bytes_at(&g_site[i], g_site[i].newb)) _exit(1);
    if (!runs(g_code, g_textSize, 1) || g_nStopped) _exit(1);
    if (g_site[SITE_CERTBUNDLE].off != 416 || g_code[104] != 0x14000009 || g_site[SITE_SEED].off != 1200 || g_site[SITE_SEED].len != 20
        || g_site[SITE_CERTCHECK].off != 601 * 4 || g_code[601] != 0xD2800020u) _exit(1);
    search();                                           /* once more, as the watch does: nothing new */
    check_sites();
}
static void without_one(void) { writable(1); g_code[600] = 0xD503201F; writable(0); change(); }
static void twice_at_once(void) { writable(1); certbundle_at(500); writable(0); change(); }
static void twice_later(void) { change(); writable(1); certbundle_at(500); writable(0); search(); check_sites(); }
static void seed_twice_later(void) { change(); writable(1); seed_at(800, 97); writable(0); search(); check_sites(); }
static void certcheck_twice_later(void) { change(); writable(1); certcheck_at(900); writable(0); search(); check_sites(); }
static void twice_in_the_second_pass(void) {
    writable(1); g_code[600] = 0xD503201F; writable(0);
    search(); apply_sites();                            /* two of three */
    writable(1); certbundle_at(500); certcheck_at(600); writable(0);
    change();
}
static void changed_back(void) { change(); writable(1); g_code[104] = 0x34000000u | 9u << 5; writable(0); search(); check_sites(); }
static void one_over_another(void) { writable(1); seed_at(200, 398); writable(0); change(); }        /* the seed's function: at 601 */
static void restless(void) { g_restless = 1; change(); }
static void protect_fails(void) { g_protectFails = 0; change(); }
static void protect_back_fails(void) { g_protectFails = 1; change(); }
static void protect_back_lies(void) { g_protectLies = 1; change(); }
static void list_fails(void) { g_listFails = 2; change(); }
static void open_code(void) { g_open = 1; if (runs(g_code, g_textSize, 1)) _exit(1); change(); if (g_closed != 3 || g_open != 1) _exit(1); }
static void with_threads(void) { pthread_t t; for (int i = 0; i < 3; i++) pthread_create(&t, NULL, idle, NULL); change_all(); }
static void suspend_fails(void) { g_suspendFails = 1; with_threads(); }
static void resume_fails(void) { g_resumeFails = 1; with_threads(); }
static void breeds(void) { g_breeds = 1; with_threads(); }

static DataPatch g_two[] = { { "one", "first", 5, "FIRST", 6, NULL }, { "two", "second", 6, "SECOND", 7, NULL } };
static void data_changes(void) { patch_data(g_two, 2); if (strcmp((char *)g_data + 200, "FIRST") || strcmp((char *)g_data + 210, "SECOND")) _exit(1); }
static void data_overlaps(void) { g_two[0].data = "FIRST of all"; g_two[0].dlen = 12; patch_data(g_two, 2); }
static void data_twice(void) { writable(1); strcpy((char *)g_data + 300, "first"); writable(0); patch_data(g_two, 2); }
static void data_protect_fails(void) { g_protectFails = 3; patch_data(g_two, 2); }

static atomic_int g_ticks;
static void *ticks(void *x) { for (;;) { atomic_fetch_add(&g_ticks, 1); usleep(500); } return x; }
static void threads_stop(void) {
    pthread_t t;
    for (int i = 0; i < 4; i++) pthread_create(&t, NULL, ticks, NULL);
    usleep(20000);
    if (stop_others()) _exit(1);
    int then = atomic_load(&g_ticks);
    usleep(50000);
    if (!then || atomic_load(&g_ticks) != then || g_nStopped < 4) _exit(1);
    if (resume_others() || g_nStopped) _exit(1);
    usleep(50000);
    if (atomic_load(&g_ticks) == then) _exit(1);
}

static void test_changes(void) {
    make_client();
    CHECK(ends(change_all, 0, NULL));
    CHECK(ends(open_code, 0, NULL));
    CHECK(ends(with_threads, 0, NULL));
    CHECK(ends(threads_stop, 0, NULL));
    CHECK(ends(without_one, EXIT_CODE, "certificate name: found 0 times"));
    CHECK(ends(twice_at_once, EXIT_CODE, "certificate bundle: found more than once"));
    CHECK(ends(twice_later, EXIT_CODE, "certificate bundle: found more than once"));
    CHECK(ends(seed_twice_later, EXIT_CODE, "seed: found more than once"));
    CHECK(ends(certcheck_twice_later, EXIT_CODE, "certificate name: found more than once"));
    CHECK(ends(twice_in_the_second_pass, EXIT_CODE, "certificate bundle: found more than once"));
    CHECK(ends(changed_back, EXIT_CODE, "certificate bundle: the client changed it back"));
    CHECK(ends(one_over_another, EXIT_CODE, "certificate name: lies over seed"));
    CHECK(ends(restless, EXIT_CODE, "does not come to rest"));
    CHECK(ends(protect_fails, EXIT_CODE, "could not be written"));
    CHECK(ends(protect_back_fails, EXIT_CODE, "could not be written"));
    CHECK(ends(protect_back_lies, EXIT_CODE, "could not be written"));
    CHECK(ends(list_fails, EXIT_CODE, "could not be listed"));
    CHECK(ends(suspend_fails, EXIT_CODE, "could not be stopped"));
    CHECK(ends(resume_fails, EXIT_CODE, "could not be resumed"));
    CHECK(ends(breeds, EXIT_CODE, "keeps starting threads"));
    CHECK(ends(data_changes, 0, NULL));
    CHECK(ends(data_overlaps, EXIT_DATA, "two: lies over one"));
    CHECK(ends(data_twice, EXIT_DATA, "one: found 2 times"));
    CHECK(ends(data_protect_fails, EXIT_DATA, "two: could not be written"));
}

/* The sandbox, past our functions: the calls here are macOS's own. No setting is read or written: macOS is only asked
 * whether it would allow it (6: a settings' name). */
extern int sandbox_check(pid_t pid, const char *operation, int type, ...);
static int may(const char *what, const char *domain) { return !sandbox_check(getpid(), what, 6, domain); }

static void sandboxed(void) {
    struct sockaddr_in in = { .sin_family = AF_INET, .sin_port = htons(9) };
    if (!may("user-preference-read", BATTLENET)) _exit(1);                              /* (the question works) */
    close_sandbox();
    static const char *const foreign[] = { BATTLENET, "net.battle.app", "NET.Battle", "com.blizzard.worldofwarcraft", OWN_DOMAIN, "org.example.mail" };
    for (size_t i = 0; i < sizeof foreign / sizeof *foreign; i++)
        if (may("user-preference-read", foreign[i]) || may("user-preference-write", foreign[i])) _exit(6);
    if (!may("user-preference-read", IDENTIFIER) || !may("user-preference-write", IDENTIFIER) || !may("user-preference-read", "com.apple.Metal")
        || may("user-preference-write", "com.apple.Metal")) _exit(7);
    parse_host("192.0.2.1", &in.sin_addr);
    if (connect(socket(AF_INET, SOCK_STREAM, 0), (struct sockaddr *)&in, sizeof in) != -1 || errno != EPERM) _exit(2);
    if (sendto(socket(AF_INET, SOCK_DGRAM, 0), "x", 1, 0, (struct sockaddr *)&in, sizeof in) != -1 || errno != EPERM) _exit(3);
    parse_host("127.0.0.1", &in.sin_addr);
    if (connect(socket(AF_INET, SOCK_STREAM, 0), (struct sockaddr *)&in, sizeof in) == -1 && errno == EPERM) _exit(4);
    struct addrinfo *r = NULL;
    if (getaddrinfo("localhost.invalid.example.com", "80", NULL, &r) == 0) _exit(5);
}

/* Settings made up for this test, asked for in every way there is. */
#define MADE_UP "emberkin.probe"
static int found_settings(void) {
    CFStringRef key = CFSTR("word"), app = CFSTR(MADE_UP), user = kCFPreferencesCurrentUser, host = kCFPreferencesAnyHost;
    CFDictionaryRef all = CFPreferencesCopyMultiple(NULL, app, user, host);
    CFArrayRef keys = CFPreferencesCopyKeyList(app, user, host);
    int n = CFPreferencesCopyAppValue(key, app) != NULL;
    n += CFPreferencesCopyValue(key, app, user, host) != NULL;
    n += all && CFDictionaryGetCount(all);
    n += keys && CFArrayGetCount(keys);
    CFPreferencesAddSuitePreferencesToApp(kCFPreferencesCurrentApplication, app);
    return n + (CFPreferencesCopyAppValue(key, kCFPreferencesCurrentApplication) != NULL);
}
static void settings_open(void) { if (found_settings() != 5) _exit(1); }
static void settings_closed(void) { close_sandbox(); if (found_settings()) _exit(1); }

static void test_sandbox(const char *root) {
    CHECK(system("/usr/bin/defaults write " MADE_UP " word made-up") == 0);
    CHECK(ends(settings_open, 0, NULL));
    CHECK(ends(settings_closed, 0, NULL));
    CHECK(system("/usr/bin/defaults delete " MADE_UP) == 0);
    char path[1024];
    snprintf(path, sizeof path, "%s/Library", root); mkdir(path, 0700);
    snprintf(path, sizeof path, "%s/Library/Preferences", root); mkdir(path, 0700);
    chdir(path);
    static const char *const names[] = { "net.battle.plist", "NET.BATTLE.plist", "com.blizzard.x.plist", "com.apple.fine.plist" };
    for (size_t i = 0; i < 4; i++) close(open(names[i], O_WRONLY | O_CREAT, 0600));
    symlink("net.battle.plist", "alias");
    int dir = open(".", O_RDONLY);
    pid_t pid = fork();
    int how = 0;
    if (!pid) {
        close_sandbox();
        /* relative, in other letters, through a link, by its folder's handle, the list of all: past foreign_path() */
        if (open(".", O_RDONLY) != -1) _exit(4);
        for (size_t i = 0; i < 3; i++) if (open(names[i], O_RDONLY) != -1 || errno != EPERM) _exit(1);
        if (open("alias", O_RDONLY) != -1 || errno != EPERM || openat(dir, names[0], O_RDONLY) != -1 || open(names[3], O_RDONLY) == -1) _exit(2);
        if (link(names[0], "second") != -1) _exit(3);
        _exit(0);
    }
    waitpid(pid, &how, 0);
    CHECK(how == 0);
    CHECK(ends(sandboxed, 0, NULL));
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;                            /* (the folder: without links on the way) */
    g_t0 = now();
    test_start_file(argv[1]);
    test_settings();
    test_network();
    test_changes();
    test_sandbox(argv[1]);
    puts(g_bad ? "failed" : "all good");
    return g_bad != 0;
}
