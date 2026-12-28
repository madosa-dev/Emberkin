#!/usr/bin/env python3
"""Posts a published release with its full changelog to Discord (.github/workflows/discord.yml runs it).

    discord_release.py v0.14.0              post it
    discord_release.py v0.14.0 --dry-run    print the messages instead

Stable releases go to the webhook in DISCORD_WEBHOOK_RELEASES, betas to the one in DISCORD_WEBHOOK_BETA. The text
is the changelog part of the release page: from "# Emberkin <version>" to "Which file do I need?". Discord shows
line breaks as they are and takes 4096 characters per embed, so wrapped lines are joined and a long changelog is
split into several messages, between sections where possible.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

REPO = "madosa-dev/Emberkin"
PAGE = f"https://github.com/{REPO}"
LIMIT = 4000
ORANGE, BLUE = 0xE8742A, 0x4C8DD6


def request(method, url, body=None, headers=None):
    data = None if body is None else json.dumps(body).encode()
    head = {"User-Agent": f"DiscordBot ({PAGE}, 1.0)", "Content-Type": "application/json", **(headers or {})}
    for _ in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data, head, method=method), timeout=30) as reply:
                text = reply.read()
                return json.loads(text) if text else None
        except urllib.error.HTTPError as error:
            text = error.read().decode(errors="replace")
            if error.code != 429:
                # Never print the address: a webhook's address is its password.
                raise SystemExit(f"{method} failed: {error.code} {text[:500]}") from None
            time.sleep(float(json.loads(text).get("retry_after", 1)) + 0.2)
    raise SystemExit(f"{method} failed: still rate limited")


def changelog(body):
    """The changelog part of a release page, and the pictures in it."""
    body = body.replace("\r\n", "\n")
    start = re.search(r"^# Emberkin .*\n", body, re.M)
    if start:
        body = body[start.end():]
    body = body.split("**Which file do I need?**")[0]
    images = re.findall(r'<img[^>]*\bsrc="(https://[^"]+)"', body) + re.findall(r"!\[[^]]*\]\((https://[^)\s]+)\)", body)
    body = re.sub(r"!\[[^]]*\]\([^)]*\)|<!--.*?-->|</?[a-zA-Z][^>]*>", "", body, flags=re.S)
    return unwrap(body), images


def unwrap(text):
    """Joins the lines of a paragraph or list item. Code blocks and tables stay."""
    out, code, joinable = [], False, False
    for line in text.split("\n"):
        line = line.rstrip()
        if line.startswith("```"):
            code = not code
            out.append(line)
            joinable = False
            continue
        if code:
            out.append(line)
            continue
        quote = line.startswith(">") and joinable and out[-1].startswith(">")
        starts = re.match(r"\s*([-*+] |\d+\. |#|>|\|)", line)
        if joinable and line and (quote or not starts):
            out[-1] += " " + line.lstrip("> ")
        else:
            out.append(line)
        joinable = bool(line) and not re.match(r"[#|]", line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def split(text, limit=LIMIT):
    """Pieces of at most limit characters, cut before a heading, else at a line, else at a space."""
    pieces = []
    while len(text) > limit:
        head = text[:limit + 1]
        cut = max((m.start() for m in re.finditer(r"\n(?=#{1,4} )", head)), default=0)
        if cut < limit // 3:
            cut = head.rfind("\n")
        if cut < limit // 3:
            cut = head.rfind(" ")
        if cut <= 0:
            cut = limit
        pieces.append(text[:cut].strip())
        text = text[cut:].strip()
    return pieces + [text] if text else pieces


def messages(release):
    text, images = changelog(release["body"] or "")
    beta = release["prerelease"]
    if beta:
        get = "**Get it:** in the launcher under **Settings → Updates → Beta**, then **Setup → Updates**"
    else:
        files = f"{PAGE}/releases/download/{release['tag_name']}"
        get = (f"**New here?** [Windows]({files}/Emberkin-Setup.exe) · [Linux]({files}/Emberkin-x86_64.AppImage)\n"
               "**Already playing?** Update in the launcher under **Setup → Updates**")
    footer = f"{get}\n**[Release on GitHub]({release['html_url']})** · [Report a bug]({PAGE}/issues/new?template=bug.yml)"
    embeds = [{"description": piece, "color": BLUE if beta else ORANGE} for piece in split(text)] or [{"color": ORANGE}]
    embeds[0].update(title=release["name"] or release["tag_name"], url=release["html_url"])
    if images:
        embeds[0]["image"] = {"url": images[0]}
    embeds.append({"description": footer, "color": embeds[0]["color"], "timestamp": release["published_at"]})
    # One message may hold 6000 characters over all its embeds: the last piece shares its message with the links.
    out = [{"embeds": [embed]} for embed in embeds[:-1]]
    if len(embeds[-2].get("description", "")) + len(footer) < 5500:
        out[-1]["embeds"].append(embeds[-1])
    else:
        out.append({"embeds": [embeds[-1]]})
    for message in out:
        message.update(username="Emberkin Releases", allowed_mentions={"parse": []})
    return out


def main():
    args = [a for a in sys.argv[1:] if a != "--dry-run"]
    if len(args) != 1:
        raise SystemExit(__doc__)
    token = os.environ.get("GH_TOKEN")
    release = request("GET", f"https://api.github.com/repos/{REPO}/releases/tags/{args[0]}",
                      headers={"Authorization": f"Bearer {token}"} if token else None)
    posts = messages(release)
    if "--dry-run" in sys.argv:
        print(json.dumps(posts, indent=1, ensure_ascii=False))
        return
    name = "DISCORD_WEBHOOK_BETA" if release["prerelease"] else "DISCORD_WEBHOOK_RELEASES"
    hook = os.environ.get(name)
    if not hook:
        raise SystemExit(f"{name} is not set")
    sent = []
    try:
        for post in posts:
            sent.append(request("POST", hook + "?wait=true", post)["id"])
    except BaseException:
        for message in sent:    # half a changelog helps nobody, and a second run would post it twice
            request("DELETE", f"{hook}/messages/{message}")
        raise
    print(f"{args[0]}: {len(sent)} messages posted")


if __name__ == "__main__":
    main()
