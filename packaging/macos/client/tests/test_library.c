/* Parts of emberkinpatch.c, called one by one: no client needed. test_client.py builds and runs it. argv[1]: a folder. */
#include "../emberkinpatch.c"

static int g_bad;
#define CHECK(x) do { if (!(x)) { g_bad++; printf("line %d: %s\n", __LINE__, #x); } } while (0)

static CFDictionaryRef file_with(const char *path, const char *body, int mode) {
    char text[2048];
    int n = snprintf(text, sizeof text, "<?xml version=\"1.0\"?><plist version=\"1.0\"><dict>%s</dict></plist>", body);
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    CHECK(write(fd, text, (size_t)n) == n);
    fchmod(fd, (mode_t)mode);
    close(fd);
    CFDictionaryRef d = read_start_file(path);
    CHECK(access(path, F_OK) != 0);                     /* gone, whatever was in it */
    return d;
}

static void test_start_file(const char *folder) {
    char path[1024], body[1500];
    snprintf(path, sizeof path, "%s/start", folder);
    CHECK(!read_start_file(path));
    CHECK(!file_with(path, "", 0644));                  /* others can read it */
    CHECK(!file_with(path, "<key>", 0600));
#define STATUS "<key>status</key><string>/dev/null</string>"
    static const char *const bad[] = { "", STATUS "<key>servers</key><string>example.com:80</string>", STATUS "<key>servers</key><string>127.0.0.1</string>",
        STATUS "<key>servers</key><string>192.0.2.1:80</string>", STATUS "<key>hosts</key><array><string>192.0.2.1</string></array>",
        STATUS "<key>servers</key><string>127.0.0.1:0</string>", STATUS "<key>servers</key><string>127.0.0.1:65536</string>",
        STATUS "<key>servers</key><string>127.0.0.1:80/x</string>", STATUS "<key>hosts</key><array><string>example.com</string></array>",
        STATUS "<key>options</key><string>x</string>", STATUS "<key>options</key><dict><key>WEB_TOKEN</key><integer>1</integer></dict>" };
    for (size_t i = 0; i < sizeof bad / sizeof *bad; i++) {
        CFDictionaryRef d = file_with(path, bad[i], 0600);
        g_nHosts = 0;
        CHECK(d && !take_start_file(d));
    }
    g_nHosts = 0;
    snprintf(body, sizeof body, "<key>status</key><string>%s/status</string><key>servers</key><string>127.0.0.1:81</string>"
        "<key>options</key><dict><key>WEB_TOKEN</key><string>made-up</string><key>GAME_ACCOUNT</key><string>WoW1</string></dict>", folder);
    CFDictionaryRef d = file_with(path, body, 0600);
    CHECK(d && take_start_file(d));
    CHECK(!strcmp(g_servers, "127.0.0.1:81") && g_nHosts == 1);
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

/* The search in a made-up piece of code, at an address like the client's. */
static void test_code(void) {
    static uint32_t code[2048];
    static uint8_t data[4096];
    size_t n = sizeof code / 4;
    g_text = g_copy = (uint8_t *)code;                  /* (never written here) */
    g_textAddr = (uint64_t)(uintptr_t)code;
    g_textSize = sizeof code;
    g_dataLo = data; g_dataHi = data + sizeof data;
    for (size_t i = 0; i < n; i++) code[i] = 0xD503201F;                                /* nop */
    find_certbundle(n); find_seed(n, 0x1234); find_certcheck(n);
    for (int i = 0; i < NSITE; i++) CHECK(g_site[i].found == 0);

    code[100] = 0x52800000u | 0x8505u << 5 | 1; code[101] = 0x72A00000u | 0x14u << 5 | 1;
    code[103] = 0x94000010; code[104] = 0x34000000u | 9u << 5;                          /* bl ; cbz w0,+9 */
    find_certbundle(n);
    CHECK(g_site[SITE_CERTBUNDLE].found == 1 && g_site[SITE_CERTBUNDLE].off == 416 && *(uint32_t *)g_site[SITE_CERTBUNDLE].newb == 0x14000009);
    memcpy(code + 500, code + 100, 20);                                                 /* a second one: not exactly once */
    find_certbundle(n);
    CHECK(g_site[SITE_CERTBUNDLE].found == 2);
    CHECK(apply_sites() == 0 && code[104] == (0x34000000u | 9u << 5));

    code[200] = 0x52800000u | 0x6f57u << 5 | 8; code[201] = 0x72A00000u | 0x57u << 5 | 8;
    code[202] = 0xB9000000u | 4u << 10 | 19u << 5 | 8;                                  /* str w8,[x19,#16] */
    code[203] = 0x10000000u | 97u << 5 | 9;                                             /* adr x9, code+300 */
    code[204] = 0xF9000000u | 4u << 10 | 19u << 5 | 9;                                  /* str x9,[x19,#32] */
    find_seed(n, g_textAddr + 0x5678);
    CHECK(g_site[SITE_SEED].found == 1 && g_site[SITE_SEED].off == 1200 && g_site[SITE_SEED].len == 20);

    strcpy((char *)data + 40, "Could not validate common name. ");
    size_t count;
    CHECK(find_data("Could not", 9, &count) == data + 40 && count == 1);
    uint64_t pc = PC(610), s = (uint64_t)(uintptr_t)(data + 40);
    code[600] = 0x94000010; code[601] = 0xAA0003F4; code[602] = 0x37000000u | 40u << 5; /* bl ; mov x20,x0 ; tbnz w0,#0,+40 */
    code[610] = enc_adrp(pc, s, 1); code[611] = 0x91000021u | (uint32_t)(s & 0xFFF) << 10;
    find_certcheck(n);
    CHECK(g_site[SITE_CERTCHECK].found == 1 && g_site[SITE_CERTCHECK].off == 601 * 4 && *(uint32_t *)g_site[SITE_CERTCHECK].newb == 0xD2800020u);
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    g_t0 = now();
    test_start_file(argv[1]);
    test_settings();
    test_network();
    test_code();
    puts(g_bad ? "failed" : "all good");
    return g_bad != 0;
}
