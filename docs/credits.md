# Credits

Emberkin stands on the shoulders of other projects – thanks to everyone who worked on them.

**The code Emberkin is built from**

| Project | What it contributes | License |
|---|---|---|
| [vMaNGOS](https://github.com/vmangos/core) | the vanilla server (1.12), the foundation of everything | GPL-2.0 |
| EternityCore by papercranedev-steve ([public state](https://github.com/Garebearius/EternityCore)) | the single-player fork of vMaNGOS with the AI companions (PartyBots) that Emberkin builds on | GPL-2.0 |
| PartyBot by papercranedev-steve | the companion addon for the 1.14.2 client | – |
| [HermesProxy](https://github.com/WowLegacyCore/HermesProxy) | translates between the modern client and the old server | GPL-3.0 |
| [HermesProxy by Xian55](https://github.com/Xian55/HermesProxy) and EternalProxy by papercranedev-steve | the further development of the proxy that Emberkin's proxy is based on | GPL-3.0 |

Emberkin's own work on these three parts lives in repositories of its own (server, addon, proxy); every
release contains their complete source code at exactly its state (`source-*.tar.gz`).

**Tools Emberkin uses** (not included)

- [Arctium WoW Launcher](https://arctium.io) – connects the client to custom servers. Emberkin builds it from Arctium's
  last MIT source (`third_party/arctium-wow-launcher`, origin and changes in `EMBERKIN.md`) and puts it into the
  client folder on request; Arctium itself does not support this version
- Optional HD textures use [Real-ESRGAN ncnn Vulkan](https://github.com/xinntao/Real-ESRGAN-ncnn-vulkan)
  ([MIT notices](https://github.com/xinntao/Real-ESRGAN-ncnn-vulkan/blob/master/LICENSE), © 2021 Xintao Wang
  and © 2019 nihui) with [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN)
  ([BSD-3-Clause](https://github.com/xinntao/Real-ESRGAN/blob/master/LICENSE), © 2021 Xintao Wang).
  The launcher downloads the [upstream package](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.2.5.0)
  on request. Its Mac ZIP lacks a license file. See also [ncnn](https://github.com/Tencent/ncnn/blob/master/LICENSE.txt)
  and [MoltenVK](https://github.com/KhronosGroup/MoltenVK/blob/main/LICENSE).
- [Proton](https://github.com/ValveSoftware/Proton) or [GE-Proton](https://github.com/GloriousEggroll/proton-ge-custom) –
  runs the Windows client on Linux; umu-launcher downloads it by itself on the first game start
- [Claude](https://www.anthropic.com/claude) by Anthropic, the [OpenAI API](https://platform.openai.com), or a local
  model through [Ollama](https://ollama.com), [LM Studio](https://lmstudio.ai) or another OpenAI-compatible server –
  let companions answer freely if you like (your own access needed)

**Shipped components**

| What | For | License | Source |
|---|---|---|---|
| CPython 3.14 from [python-build-standalone](https://github.com/astral-sh/python-build-standalone) with [PyMySQL](https://github.com/PyMySQL/PyMySQL) and the [Anthropic SDK](https://github.com/anthropics/anthropic-sdk-python) | launcher (runtime) | PSF, PyMySQL MIT, SDK Apache-2.0 with earlier MIT contributions | [cpython](https://github.com/python/cpython) |
| [MariaDB Server](https://mariadb.org) 11.8 | the database (runtime) | GPL-2.0 | [mariadb/server](https://github.com/MariaDB/server) |
| [umu-launcher](https://github.com/Open-Wine-Components/umu-launcher) 1.4 | starts the client with Proton (runtime) | GPL-3.0 | [umu-launcher](https://github.com/Open-Wine-Components/umu-launcher) |
| [MariaDB Connector/C](https://github.com/mariadb-corporation/mariadb-connector-c), [OpenSSL 3](https://www.openssl.org), [zlib](https://zlib.net) and libstdc++ from Ubuntu 24.04 | the Linux server's libraries | LGPL-2.1, Apache-2.0, zlib, GPL with runtime exception | [Ubuntu packages](https://packages.ubuntu.com/noble/) |
| [OpenSSL 3.5](https://openssl-library.org/) | Windows server login and encryption | Apache-2.0 | [OpenSSL releases](https://github.com/openssl/openssl/releases), see `server/bin/OpenSSL-NOTICE.txt` for the exact source |
| [.NET runtime](https://github.com/dotnet/runtime) | included in the proxy | MIT | [dotnet/runtime](https://github.com/dotnet/runtime) |
| [Noto Sans](https://github.com/notofonts/latin-greek-cyrillic) | the launcher's text font (subset to Latin) | OFL-1.1 | [notofonts](https://github.com/notofonts/latin-greek-cyrillic) |
| [URW++ Core 35 Fonts](https://github.com/ArtifexSoftware/urw-base35-fonts): URW Bookman and P052 | the launcher's headings and tagline | AGPL-3.0 with font exception | [urw-base35-fonts](https://github.com/ArtifexSoftware/urw-base35-fonts) |

**Mac editions**

| Component | Use and notices |
|---|---|
| [MySQL Community Server 8.4](https://github.com/mysql/mysql-server/tree/8.4) | Database and command-line tools, GPL-2.0. Oracle's `licenses/mysql/LICENSE` in the runtime covers bundled components including OpenSSL, Protocol Buffers and ICU. The matching source archive is attached to the same release and named in `licenses/SOURCE.md`. |
| [MySQL Connector/C](https://github.com/mysql/mysql-server/blob/8.4/LICENSE) | The server's libmysqlclient comes from the same Oracle build, GPL-2.0 with the Universal FOSS Exception. See the same source archive and `lib/licenses/` in the server package. |
| [OpenSSL 3](https://github.com/openssl/openssl) from [Homebrew](https://formulae.brew.sh/formula/openssl@3) | Server encryption, including the legacy provider, Apache-2.0. Library paths and signatures adjusted for distribution. See `lib/licenses/` for the license and vMaNGOS OpenSSL exception. |
| [Python standalone build](https://github.com/astral-sh/python-build-standalone), [psutil](https://github.com/giampaolo/psutil) and [cryptography](https://github.com/pyca/cryptography) | PSF and bundled library licenses, BSD-3-Clause and Apache-2.0 or BSD-3-Clause respectively. See `licenses/python/` and `licenses/python-packages/` in the runtime. |
| .NET and proxy dependencies | See `licenses/` in the proxy for the .NET MIT license and third-party notices, Bouncy Castle and Sep (MIT), Google.Protobuf (BSD-3-Clause), Serilog (Apache-2.0) and package versions. |
| Classic-Launcher by b4bass and Arctium | The Mac client helper uses code from both. The two MIT notices are included beside it in `contrib/eternity-admin/native-client/` in the launcher archive. |

Which versions exactly a release contains is listed in its `manifest.json` and in `runtime/NOTICE`.
