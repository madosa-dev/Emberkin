/* Parts of emberkinpatch.c, called one by one: no client needed. test_client.py builds and runs it. argv[1]: a folder. */
#include <mach/mach.h>
#include <mach/mach_vm.h>
#include <pthread.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

/* What macOS answers can be made to fail here, from the n-th call on (-1: never). */
static int g_protectFails = -1, g_protectLies = -1, g_suspendFails = -1, g_resumeFails = -1, g_listFails = -1, g_breeds, g_restless;
static int g_protectFailsOnce, g_inTheWay;                /* only the n-th call; so often a thread stands where g_way points */
static const void *g_way;
static int now_fails(int *n) { return *n >= 0 && (*n == 0 || (*n)-- == 0); }
static int g_open, g_closed;            /* the client leaves its code open for writing, which macOS lets no new program do */
static vm_address_t g_shut[8];
static kern_return_t fake_protect(vm_map_t t, vm_address_t a, vm_size_t n, boolean_t max, vm_prot_t p) {
    if (now_fails(&g_protectFails) || (g_protectFailsOnce && !--g_protectFailsOnce)) return KERN_PROTECTION_FAILURE;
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
static kern_return_t fake_state(thread_act_t t, thread_state_flavor_t f, thread_state_t s, mach_msg_type_number_t *n) {
    kern_return_t said = thread_get_state(t, f, s, n);
    if (g_inTheWay && g_inTheWay--) arm_thread_state64_set_pc_fptr(*(arm_thread_state64_t *)s, (void *)(uintptr_t)g_way);
    return said;
}
#define vm_protect fake_protect
#define thread_get_state fake_state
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
#define PORTS "<key>ports</key><array><integer>1119</integer><integer>8086</integer></array>"
#define PORT(x) "<key>ports</key><array>" x "</array>"

/* what a file holds, "" when there is none */
static const char *text_in(const char *path) {
    static char text[1300];
    int fd = open(path, O_RDONLY | O_NOFOLLOW);
    ssize_t n = fd < 0 ? 0 : read(fd, text, sizeof text - 1);
    close(fd);
    text[n > 0 ? n : 0] = 0;
    return text;
}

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
        "<key>servers</key><string>192.0.2.1:80</string>",
        "<key>servers</key><string>127.0.0.1:0</string>", "<key>servers</key><string>127.0.0.1:65536</string>",
        "<key>servers</key><string>127.0.0.1:80/x</string>",
        "<key>options</key><string>x</string>", "<key>options</key><dict><key>WEB_TOKEN</key><integer>1</integer></dict>" };
    static const char *const badPorts[] = { "", "<key>hosts</key><array><string>127.0.0.1</string></array>", "<key>ports</key><integer>1119</integer>",
        PORT(""), PORT("<integer>0</integer>"), PORT("<integer>65536</integer>"), PORT("<integer>-1</integer>"), PORT("<string>1119</string>"),
        PORT("<string>*</string>"), PORT("<real>1119.5</real>"), PORT("<integer>1119</integer><integer>4294968415</integer>"),
        PORT("<integer>1</integer><integer>2</integer><integer>3</integer><integer>4</integer><integer>5</integer><integer>6</integer><integer>7</integer>"
             "<integer>8</integer><integer>9</integer>") };
    char body[1500];
    size_t nBad = sizeof bad / sizeof *bad;
    for (size_t i = 0; i < nBad + sizeof badPorts / sizeof *badPorts; i++) {
        if (i < nBad) snprintf(body, sizeof body, OURS PORTS "%s", bad[i]);
        else snprintf(body, sizeof body, OURS "%s", badPorts[i - nBad]);
        put_file(path, body, 0600);
        CFDictionaryRef d = read_start_file(at);
        CHECK(access(path, F_OK) != 0);                 /* ours: gone, whatever was in it */
        CHECK(d && !take_start_file(d));
    }
    put_file(path, OURS PORTS "<key>servers</key><string>127.0.0.1:81</string><key>options</key><dict><key>WEB_TOKEN</key><string>made-up</string>"
        "<key>GAME_ACCOUNT</key><string>WoW1</string></dict>", 0600);
    CFDictionaryRef d = read_start_file(at);
    CHECK(d && take_start_file(d));
    CHECK(!strcmp(g_servers, "127.0.0.1:81") && g_nPorts == 2 && g_ports[0] == 1119 && g_ports[1] == 8086);

    g_folder = at;
    snprintf(path, sizeof path, "%s/status.json", folder);
    status("starting", 0, "");
    status("ready", 0, "");                             /* over our own */
    CHECK(strstr(text_in(path), "ready"));
    unlink(path);
    put_file(path, "somebody's", 0600);                 /* in its place since then */
    status("failed", 1, "");
    CHECK(strstr(text_in(path), "somebody's"));
    snprintf(other, sizeof other, "%s/status.new", folder);
    CHECK(access(other, F_OK) != 0);
    unlink(path);
    g_folder = -1;
}

/* A start as the client does it, with this folder's start.plist, in a process of its own. */
static char g_start[1024];
static void start_here(void) { setenv("EMBERKIN_CLIENT_START", g_start, 1); emberkinpatch_init(); }

static void test_status(const char *root) {
    char folder[900], file[1024], log_[1024];
    snprintf(folder, sizeof folder, "%s/start-status", root);
    snprintf(g_start, sizeof g_start, "%s/start.plist", folder);
    snprintf(file, sizeof file, "%s/status.json", folder);
    snprintf(log_, sizeof log_, "%s/client.log", folder);
    mkdir(folder, 0700);
    /* no orders of ours in it: somebody's folder, nothing is written */
    put_file(file, "somebody's", 0600);
    CHECK(ends(start_here, EXIT_START, "missing or not valid"));
    CHECK(strstr(text_in(file), "somebody's") && access(log_, F_OK) != 0);
    unlink(file);
    CHECK(ends(start_here, EXIT_START, "missing or not valid"));
    CHECK(access(file, F_OK) != 0 && access(log_, F_OK) != 0);
    put_file(g_start, "<key>emberkin</key><string>start-2</string>", 0600);
    CHECK(ends(start_here, EXIT_START, "missing or not valid"));
    CHECK(access(file, F_OK) != 0 && access(log_, F_OK) != 0 && access(g_start, F_OK) == 0);
    /* accepted, but a status.json lies there already */
    put_file(g_start, OURS PORTS, 0600);
    put_file(file, "somebody's", 0600);
    CHECK(ends(start_here, EXIT_CLIENT, "this is not the Mac client"));
    CHECK(strstr(text_in(file), "somebody's") && access(g_start, F_OK) != 0);
    unlink(file);
    unlink(log_);
    put_file(g_start, OURS PORTS, 0600);
    CHECK(ends(start_here, EXIT_CLIENT, "this is not the Mac client"));
    CHECK(strstr(text_in(file), "failed") && access(log_, F_OK) == 0);
}

/* a local program that listens: its port */
static uint16_t listener(void) {
    struct sockaddr_in in = { .sin_family = AF_INET, .sin_addr.s_addr = htonl(INADDR_LOOPBACK) };
    socklen_t n = sizeof in;
    int s = socket(AF_INET, SOCK_STREAM, 0);
    CHECK(bind(s, (struct sockaddr *)&in, sizeof in) == 0 && listen(s, 8) == 0 && getsockname(s, (struct sockaddr *)&in, &n) == 0);
    return ntohs(in.sin_port);
}
static uint16_t g_proxy, g_second, g_stranger;          /* two of the proxy, one of another program */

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
    g_ports[0] = g_proxy = listener();
    g_ports[1] = g_second = listener();
    g_nPorts = 2;
    g_stranger = listener();
    struct sockaddr_in in = { .sin_family = AF_INET, .sin_port = htons(g_proxy) };
    struct sockaddr_in6 six = { .sin6_family = AF_INET6, .sin6_port = htons(g_proxy), .sin6_addr = IN6ADDR_LOOPBACK_INIT };
    inet_pton(AF_INET, "127.0.0.1", &in.sin_addr);
    CHECK(!allowed((struct sockaddr *)&in));            /* not before every change is in place */
    atomic_store(&g_ready, 1);
    CHECK(allowed((struct sockaddr *)&in));
    CHECK(!allowed((struct sockaddr *)&six));
    CHECK(my_connect(socket(AF_INET, SOCK_STREAM, 0), (struct sockaddr *)&in, sizeof in) == 0);
    in.sin_port = htons(g_second);
    CHECK(my_connect(socket(AF_INET, SOCK_STREAM, 0), (struct sockaddr *)&in, sizeof in) == 0);
    in.sin_port = htons(g_stranger);                    /* listens as well, and is none of ours */
    CHECK(!allowed((struct sockaddr *)&in));
    CHECK(my_connect(socket(AF_INET, SOCK_STREAM, 0), (struct sockaddr *)&in, sizeof in) == -1 && errno == ECONNREFUSED);
    in.sin_port = htons(g_proxy);
    inet_pton(AF_INET, "192.0.2.1", &in.sin_addr);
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

/* ---- own files: the list, the files, the four places in the made-up client */
static Own g_twoFiles[] = { { 5, "/own/five.blp" }, { 187127, "/own/grass.blp" } };
enum { LOOKUP = 1000, BY_ID = 1100, BY_NAME = 1200, WHOLE = 1400 };
static uint32_t to(size_t from, size_t at) { return 0x94000000u | ((uint32_t)(at - from) & 0x03FFFFFF); }
static void table_at(size_t i, size_t slot) {                       /* adrp x0 ; ldr x0,[x0,#o] */
    uint64_t a = (uint64_t)(uintptr_t)(g_data + 1024 + 8 * slot);
    g_code[i] = enc_adrp(PC(i), a, 0); g_code[i + 1] = 0xF9400000u | (uint32_t)(a & 0xFFF) / 8 << 10;
}
/* This one can be called: without buckets it answers with the ID itself, as the client's would with its own path. */
static void lookup_at(size_t i) {
    static const uint32_t f[] = { 0xA9BD57F6, 0xA9014FF4, 0xA9027BFD, 0x910083FD, 0xAA0103F4, 0xAA0003F5, 0xF9409AA8, 0xB4000008 | 7 << 5,
        0x93407E89, 0xCA498529, 0xD29199AA, 0xF2BDAAAA, 0xF2D5FAEA, 0xF2FFEA2A, 0xAA1403E0, 0xA9427BFD, 0xA9414FF4, 0xA8C357F6, 0xD65F03C0 };
    memcpy(g_code + i, f, sizeof f);
}
static void by_id_at(size_t i, size_t lookup, size_t slot) {
    g_code[i] = 0x36000000u | 20u << 5 | 2; table_at(i + 1, slot); g_code[i + 3] = to(i + 3, lookup);
    g_code[i + 4] = 0xF100001F; g_code[i + 5] = 0x9A8003F5; g_code[i + 6] = 0xB4000000u | 14u << 5 | 21;
}
static void by_name_at(size_t i, size_t slot) {
    g_code[i] = 0x36000000u | 20u << 5 | 21; g_code[i + 1] = 0xB90017FF; table_at(i + 2, slot); g_code[i + 4] = 0xB4000000u | 16u << 5;
    g_code[i + 5] = 0x910053E2; g_code[i + 6] = 0xAA1303E1; g_code[i + 7] = to(i + 7, 50); g_code[i + 8] = 0xB4000000u | 12u << 5; g_code[i + 9] = 0xAA0003F5;
}
static void whole_at(size_t i, size_t lookup, size_t slot) {
    g_code[i] = 0x36000000u | 26u << 5 | 20; table_at(i + 1, slot); g_code[i + 3] = to(i + 3, lookup);
    g_code[i + 4] = 0xF100001F; g_code[i + 5] = 0x9A8003E0; g_code[i + 6] = 0xF100035F; g_code[i + 7] = 0xFA401800; g_code[i + 8] = 0x54000001u | 5u << 5;
}
static uint32_t g_before[WORDS];
static void own_client(void) {
    writable(1);
    lookup_at(LOOKUP); by_id_at(BY_ID, LOOKUP, 0); by_name_at(BY_NAME, 0); whole_at(WHOLE, LOOKUP, 0);
    writable(0);
    memcpy(g_before, g_code, sizeof g_before);
    snprintf(g_ownFolder, sizeof g_ownFolder, "/own");
    g_own = g_twoFiles; g_nOwn = 2;
}
/* the start went on, the client's four places are as they were */
static void none_changed(const char *why) {
    change();
    for (int i = 0; i < NSITE; i++) if (!g_site[i].done) _exit(1);
    if (!strstr(g_ownWhy, why)) { fprintf(stderr, "said: %s\n", g_ownWhy); _exit(2); }
    if (atomic_load(&g_ownOn) || memcmp(g_code + LOOKUP, g_before + LOOKUP, 600 * 4) || !runs(g_code, g_textSize, 1) || g_nStopped) _exit(3);
}
static const char *ask(int64_t id) {                                 /* as the client does; the upper half of the register is not the ID's */
    static uint64_t table[64];
    return ((const char *(*)(void *, int64_t))(void *)(g_code + LOOKUP))(table, id);
}
static void own_change(void) {
    own_client();
    atomic_store(&g_ownAsked, 0);
    if (ask(5) != (char *)5) _exit(1);
    change_all();
    if (!atomic_load(&g_ownOn) || *g_ownWhy || g_code[BY_ID] != 0xD503201F || g_code[BY_NAME] != 0xD503201F || g_code[WHOLE] != 0xD503201F) _exit(2);
    for (size_t i = LOOKUP; i < WORDS; i++) if (g_code[i] != g_before[i] && i != BY_ID && i != BY_NAME && i != WHOLE && (i < LOOKUP || i >= LOOKUP + 4)) _exit(3);
    if (strcmp(ask(5), "/own/five.blp") || strcmp(ask(187127), "/own/grass.blp") || strcmp(ask(5 | 7LL << 32), "/own/five.blp")) _exit(4);
    if (ask(6) != (char *)6 || ask(0) || ask(0xFFFFFFFB) != (char *)0xFFFFFFFB || ask(200000) != (char *)200000) _exit(5);      /* the client's own */
    if (atomic_load(&g_ownAsked) != 3) _exit(6);
    check_own_sites();
    if (!atomic_load(&g_ownOn)) _exit(7);
}
static void own_without_lookup(void) { own_client(); writable(1); g_code[LOOKUP + 11]++; writable(0); g_before[LOOKUP + 11]++; none_changed("lookup of own files: found 0 times"); }
static void own_without_id(void) { own_client(); writable(1); g_code[BY_ID] ^= 1; writable(0); g_before[BY_ID] ^= 1; none_changed("own files by ID: found 0 times"); }
static void own_without_name(void) { own_client(); writable(1); g_code[BY_NAME + 1]++; writable(0); g_before[BY_NAME + 1]++; none_changed("own files by name: found 0 times"); }
static void own_without_whole(void) { own_client(); writable(1); g_code[WHOLE + 7]++; writable(0); g_before[WHOLE + 7]++; none_changed("whole own files by ID: found 0 times"); }
static void own_changed_again(void (*add)(void), const char *why) { own_client(); writable(1); add(); writable(0); memcpy(g_before, g_code, sizeof g_before); none_changed(why); }
static void second_lookup(void) { lookup_at(1300); }
static void second_id(void) { by_id_at(1300, LOOKUP, 0); }
static void second_name(void) { by_name_at(1300, 0); }
static void second_whole(void) { whole_at(1300, LOOKUP, 0); }
static void whole_other_lookup(void) { whole_at(WHOLE, 50, 0); }
static void whole_other_table(void) { whole_at(WHOLE, LOOKUP, 1); }
static void other_lookup(void) { by_id_at(BY_ID, 50, 0); }
static void other_table(void) { by_name_at(BY_NAME, 1); }
static void own_lookup_twice(void) { own_changed_again(second_lookup, "lookup of own files: found 2 times"); }
static void own_id_twice(void) { own_changed_again(second_id, "own files by ID: found 2 times"); }
static void own_name_twice(void) { own_changed_again(second_name, "own files by name: found 2 times"); }
static void own_whole_twice(void) { own_changed_again(second_whole, "whole own files by ID: found 2 times"); }
static void own_whole_other_lookup(void) { own_changed_again(whole_other_lookup, "do not belong together"); }
static void own_whole_other_table(void) { own_changed_again(whole_other_table, "do not belong together"); }
static void own_other_lookup(void) { own_changed_again(other_lookup, "do not belong together"); }
static void own_other_table(void) { own_changed_again(other_table, "do not belong together"); }
/* Two calls for each place, three places before ours: every one of our eight fails once, and what was changed goes back. */
static int g_nth;
static void own_write_fails(void) { own_client(); g_protectFailsOnce = 6 + g_nth; none_changed("could not be written"); }
static void own_no_way_back(void) { own_client(); g_protectFails = 6 + 2; change(); }
static void own_in_the_way(void) {
    pthread_t t;
    pthread_create(&t, NULL, idle, NULL);
    own_client();
    g_way = g_code + LOOKUP + 3; g_inTheWay = 3;                   /* gone at the fourth look */
    change();
    if (!atomic_load(&g_ownOn) || g_inTheWay || strcmp(ask(5), "/own/five.blp")) _exit(1);
}
static void own_always_in_the_way(void) { pthread_t t; pthread_create(&t, NULL, idle, NULL); own_client(); g_way = g_code + LOOKUP; g_inTheWay = 1 << 30; none_changed("always in use"); }
static void own_changed_back(void) {
    own_client();
    change();
    writable(1); g_code[BY_ID] = g_before[BY_ID]; writable(0);
    check_own_sites();
    if (atomic_load(&g_ownOn) || !strstr(g_ownWhy, "own files by ID: the client changed it back") || ask(5) != (char *)5) _exit(1);
}

#define FILES(folder, names) OURS PORTS "<key>files</key><dict><key>folder</key><string>" folder "</string><key>names</key><dict>" names "</dict></dict>"
#define NAME(id, path) "<key>" id "</key><string>" path "</string>"

/* The start goes on whatever is in "files": 1 when there is a table then. */
static int takes(int at, const char *path, const char *body) {
    *g_ownFolder = *g_ownWhy = 0; g_nOwn = 0; g_own = NULL;
    put_file(path, body, 0600);
    CFDictionaryRef d = read_start_file(at);
    CHECK(d && take_start_file(d));
    CHECK(!*g_ownFolder == !g_nOwn && !g_nOwn == !!*g_ownWhy);
    return g_nOwn > 0;
}

static void write_table(void) { ((Own *)(uintptr_t)g_own)->id = 1; }

static void test_own_list(const char *root) {
    char folder[900], path[1024];
    snprintf(folder, sizeof folder, "%s/start-own", root);
    snprintf(path, sizeof path, "%s/start.plist", folder);
    mkdir(folder, 0700);
    int at = start_folder(path);
    CHECK(takes(at, path, FILES("/a b/files", NAME("187127", "x/grass.blp") NAME("5", "five.blp") NAME("2147483647", "last"))));
    CHECK(g_nOwn == 3 && g_own[0].id == 5 && g_own[1].id == 187127 && g_own[2].id == INT32_MAX);
    CHECK(!strcmp(own_file(5), "/a b/files/five.blp") && !strcmp(own_file(187127), "/a b/files/x/grass.blp") && !own_file(6) && !own_file(-5) && !own_file(0));
    pid_t pid = fork();
    int how = 0;
    if (!pid) { write_table(); _exit(0); }
    waitpid(pid, &how, 0);
    CHECK(WIFSIGNALED(how));                             /* nothing changes the table any more */
    static const char *const bad[] = { FILES("/a", ""), FILES("a", NAME("5", "x")), FILES("/a/../b", NAME("5", "x")), FILES("", NAME("5", "x")),
        FILES("/a\"(allow file*)", NAME("5", "x")), FILES("/a\\b", NAME("5", "x")),
        FILES("/a", NAME("0", "x")), FILES("/a", NAME("-5", "x")), FILES("/a", NAME("+5", "x")), FILES("/a", NAME("05", "x")), FILES("/a", NAME("2147483648", "x")),
        FILES("/a", NAME("5x", "x")), FILES("/a", NAME("99999999999999", "x")), FILES("/a", NAME("", "x")),
        FILES("/a", NAME("5", "")), FILES("/a", NAME("5", "/etc/hosts")), FILES("/a", NAME("5", "../x")), FILES("/a", NAME("5", "x/../../y")),
        FILES("/a", NAME("5", "./x")), FILES("/a", NAME("5", "x//y")), FILES("/a", NAME("5", "x/")), FILES("/a", NAME("5", "..\\x")), FILES("/a", NAME("5", "x\ny")),
        FILES("/a", NAME("5", "good") NAME("6", "../bad")), FILES("/a", "<key>5</key><integer>1</integer>"),
        OURS PORTS "<key>files</key><string>/a</string>", OURS PORTS "<key>files</key><dict/>",
        OURS PORTS "<key>files</key><dict><key>folder</key><string>/a</string><key>names</key><array/></dict>" };
    for (size_t i = 0; i < sizeof bad / sizeof *bad; i++) if (takes(at, path, bad[i])) { g_bad++; printf("taken: %s\n", bad[i]); }
    char body[1500], name[300];
    for (int n = 256; n <= 257; n++) {                   /* "/a/" and the name: 259 bytes at most */
        memset(name, 'x', sizeof name); name[n] = 0;
        snprintf(body, sizeof body, FILES("/a", NAME("5", "%s")), name);
        CHECK(takes(at, path, body) == (n == 256));
    }
    CFMutableDictionaryRef names = CFDictionaryCreateMutable(NULL, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    for (int i = 1; i <= MAX_OWN + 1; i++) {
        CFStringRef id = CFStringCreateWithFormat(NULL, NULL, CFSTR("%d"), i);
        CFDictionarySetValue(names, id, CFSTR("x"));
        CFRelease(id);
        if (i < MAX_OWN) continue;
        const void *k[] = { CFSTR("folder"), CFSTR("names") }, *v[] = { CFSTR("/a"), names };
        CFDictionaryRef files = CFDictionaryCreate(NULL, k, v, 2, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
        *g_ownFolder = 0; g_nOwn = 0;
        take_own_files(files);
        CHECK(g_nOwn == (i == MAX_OWN ? MAX_OWN : 0) && !*g_ownFolder == (i > MAX_OWN));
        CFRelease(files);
    }
    CFRelease(names);

    /* what the start says of them */
    g_folder = at; g_ownWhy[0] = 0; g_nOwn = 2;
    atomic_store(&g_ownOn, 1);
    status("ready", 0, "");
    snprintf(path, sizeof path, "%s/status.json", folder);
    CHECK(strstr(text_in(path), "\"files\": 2, \"files_problem\": \"\""));
    own_off("no reason");
    status("ready", 0, "");
    CHECK(strstr(text_in(path), "\"files\": 0, \"files_problem\": \"no reason\""));
    g_folder = -1; g_ownWhy[0] = 0; *g_ownFolder = 0; g_nOwn = 0;
    g_ports[0] = g_proxy; g_ports[1] = g_second; g_nPorts = 2;                          /* (the start files named others) */
}

/* No setting is read or written: macOS is only asked whether it would allow it (6: a settings' name). */
extern int sandbox_check(pid_t pid, const char *operation, int type, ...);
static int may(const char *what, const char *domain) { return !sandbox_check(getpid(), what, 6, domain); }

static char g_ownRoot[900];                              /* <root>/own files/files, with a, sub/b in it */
static void own_folder(void) { snprintf(g_ownFolder, sizeof g_ownFolder, "%s", g_ownRoot); g_own = g_twoFiles; g_nOwn = 2; }
static int usable(const char *a, const char *b) {
    static char first[1024], second[1024];
    snprintf(first, sizeof first, "%s/%s", g_ownRoot, a); snprintf(second, sizeof second, "%s/%s", g_ownRoot, b);
    own_folder(); *g_ownWhy = 0;
    g_twoFiles[0].path = first; g_twoFiles[1].path = second;
    check_own_files();
    CHECK(!*g_ownFolder == !!*g_ownWhy);
    int yes = *g_ownFolder != 0;
    *g_ownFolder = 0; g_nOwn = 0;
    return yes;
}

/* Inside the sandbox: they can be read, and that is all; the rest is as without them. */
static void own_sandboxed(void) {
    char elsewhere[1024], path[1024];
    snprintf(elsewhere, sizeof elsewhere, "%s/../elsewhere", g_ownRoot);
    own_folder();
    close_sandbox();
    check_own_files();
    if (!*g_ownFolder) _exit(1);
    if (chdir(g_ownRoot)) _exit(2);
    int fd = open("a", O_RDONLY);
    char c;
    if (fd < 0 || read(fd, &c, 1) != 1 || c != 'a') _exit(3);
    if (open("a", O_WRONLY) != -1 || errno != EPERM || open("new", O_WRONLY | O_CREAT, 0600) != -1 || errno != EPERM || truncate("sub/b", 0) != -1 || errno != EPERM) _exit(4);
    if (unlink("a") != -1 || rename("a", "c") != -1 || rename("a", elsewhere) != -1 || mkdir("folder", 0700) != -1 || chmod("a", 0777) != -1 || symlink("a", "l") != -1) _exit(5);
    if (mmap(NULL, 16384, PROT_READ | PROT_EXEC, MAP_PRIVATE, fd, 0) != MAP_FAILED) _exit(6);
    snprintf(path, sizeof path, "%s/a", g_ownRoot);       /* (1: a path) */
    if (sandbox_check(getpid(), "file-read-data", 1, path) || !sandbox_check(getpid(), "file-map-executable", 1, path)
        || !sandbox_check(getpid(), "process-exec*", 1, path)) _exit(9);
    int other = open(elsewhere, O_WRONLY | O_CREAT, 0600);
    if (other < 0 || write(other, "x", 1) != 1 || unlink(elsewhere)) _exit(7);
    struct sockaddr_in in = { .sin_family = AF_INET, .sin_port = htons(g_stranger) };
    inet_pton(AF_INET, "127.0.0.1", &in.sin_addr);
    if (may("user-preference-read", BATTLENET) || connect(socket(AF_INET, SOCK_STREAM, 0), (struct sockaddr *)&in, sizeof in) != -1 || errno != EPERM) _exit(8);
}

static void test_own_files(const char *root) {
    char path[1024];
    snprintf(path, sizeof path, "%s/own files", root); mkdir(path, 0700);
    snprintf(g_ownRoot, sizeof g_ownRoot, "%s/own files/files", root); mkdir(g_ownRoot, 0700);
    snprintf(path, sizeof path, "%s/sub", g_ownRoot); mkdir(path, 0700);
    static const char *const names[] = { "a", "sub/b", "closed" };
    for (int i = 0; i < 3; i++) {
        snprintf(path, sizeof path, "%s/%s", g_ownRoot, names[i]);
        int fd = open(path, O_WRONLY | O_CREAT, i == 2 ? 0 : 0755);
        CHECK(write(fd, "a", 1) == 1);
        close(fd);
    }
    snprintf(path, sizeof path, "%s/alias", g_ownRoot); symlink("a", path);
    snprintf(path, sizeof path, "%s/way", g_ownRoot); symlink("sub", path);
    snprintf(path, sizeof path, "%s/pipe", g_ownRoot); mkfifo(path, 0600);
    CHECK(usable("a", "sub/b"));
    CHECK(!usable("a", "gone") && !usable("alias", "a") && !usable("a", "way/b") && !usable("sub", "a") && !usable("a", "pipe") && !usable("closed", "a"));
    char real[900];
    memcpy(real, g_ownRoot, sizeof real);
    snprintf(path, sizeof path, "%s/shortcut", root); symlink("own files/files", path);
    snprintf(g_ownRoot, sizeof g_ownRoot, "%s/shortcut", root);
    CHECK(!usable("a", "sub/b"));                         /* the folder itself through a link */
    memcpy(g_ownRoot, real, sizeof real);
    CHECK(usable("a", "sub/b"));                          /* (sets the two paths for the sandbox) */
    CHECK(ends(own_sandboxed, 0, NULL));

    g_twoFiles[0].path = "/own/five.blp"; g_twoFiles[1].path = "/own/grass.blp"; *g_ownWhy = 0;
    CHECK(ends(own_change, 0, NULL));
    CHECK(ends(own_without_lookup, 0, NULL));
    CHECK(ends(own_without_id, 0, NULL));
    CHECK(ends(own_without_name, 0, NULL));
    CHECK(ends(own_without_whole, 0, NULL));
    CHECK(ends(own_whole_twice, 0, NULL));
    CHECK(ends(own_whole_other_lookup, 0, NULL));
    CHECK(ends(own_whole_other_table, 0, NULL));
    CHECK(ends(own_lookup_twice, 0, NULL));
    CHECK(ends(own_id_twice, 0, NULL));
    CHECK(ends(own_name_twice, 0, NULL));
    CHECK(ends(own_other_lookup, 0, NULL));
    CHECK(ends(own_other_table, 0, NULL));
    for (g_nth = 1; g_nth <= 2 * NOWN; g_nth++) CHECK(ends(own_write_fails, 0, NULL));
    CHECK(ends(own_no_way_back, EXIT_CODE, "could not be put back"));
    CHECK(ends(own_in_the_way, 0, NULL));
    CHECK(ends(own_always_in_the_way, 0, NULL));
    CHECK(ends(own_changed_back, 0, NULL));
}

/* The sandbox, past our functions: the calls here are macOS's own. */

static void sandboxed(void) {
    struct sockaddr_in in = { .sin_family = AF_INET, .sin_port = htons(9) };
    if (!may("user-preference-read", BATTLENET)) _exit(1);                              /* (the question works) */
    close_sandbox();
    static const char *const foreign[] = { BATTLENET, "net.battle.app", "NET.Battle", "com.blizzard.worldofwarcraft", OWN_DOMAIN, "org.example.mail" };
    for (size_t i = 0; i < sizeof foreign / sizeof *foreign; i++)
        if (may("user-preference-read", foreign[i]) || may("user-preference-write", foreign[i])) _exit(6);
    if (!may("user-preference-read", IDENTIFIER) || !may("user-preference-write", IDENTIFIER) || !may("user-preference-read", "com.apple.Metal")
        || may("user-preference-write", "com.apple.Metal")) _exit(7);
    inet_pton(AF_INET, "192.0.2.1", &in.sin_addr);
    if (connect(socket(AF_INET, SOCK_STREAM, 0), (struct sockaddr *)&in, sizeof in) != -1 || errno != EPERM) _exit(2);
    if (sendto(socket(AF_INET, SOCK_DGRAM, 0), "x", 1, 0, (struct sockaddr *)&in, sizeof in) != -1 || errno != EPERM) _exit(3);
    inet_pton(AF_INET, "127.0.0.1", &in.sin_addr);
    in.sin_port = htons(g_proxy);
    if (connect(socket(AF_INET, SOCK_STREAM, 0), (struct sockaddr *)&in, sizeof in)) _exit(4);
    in.sin_port = htons(g_second);
    if (connect(socket(AF_INET, SOCK_STREAM, 0), (struct sockaddr *)&in, sizeof in)) _exit(4);
    in.sin_port = htons(g_stranger);
    if (connect(socket(AF_INET, SOCK_STREAM, 0), (struct sockaddr *)&in, sizeof in) != -1 || errno != EPERM) _exit(8);
    if (sendto(socket(AF_INET, SOCK_DGRAM, 0), "x", 1, 0, (struct sockaddr *)&in, sizeof in) != -1 || errno != EPERM) _exit(9);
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
    test_status(argv[1]);
    test_settings();
    test_network();
    test_changes();
    test_own_list(argv[1]);
    test_own_files(argv[1]);
    test_sandbox(argv[1]);
    puts(g_bad ? "failed" : "all good");
    return g_bad != 0;
}
