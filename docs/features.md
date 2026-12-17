# Features

Everything Emberkin does, in detail. The short version is in the [README](../README.md).

## Companions with a mind of their own

- You meet adventurers out in the world and invite them into your group. After travelling together for a
  while they ask whether they may stay for good, and later even whether they should move into your
  character list.
- Every companion has a way of their own: chatty, taciturn, easygoing, homely, tinkerer or collector. You
  hear it in every line they say.
- Affection grows with every fight and every quest. It unlocks trust (swapping gear, sorting bags,
  summoning, portals, crafting on request) and brings traits such as *Night Owl*, *Collector* or
  *Last Stand*.
- They talk with you in group chat and in whispers. They know their gear, bags, gold and quests with
  progress, and answer with clickable item links. With an AI they answer freely instead of with fixed
  lines: your own Claude or OpenAI key, or for free a model on your own PC through Ollama or LM Studio (or
  any other OpenAI-compatible server, such as OpenRouter). You choose it on the launcher's AI chat page.
- With an AI they also act on what you say: "I'm thirsty" brings water, "take us to Ironforge" a portal,
  "sheep the big one" a polymorph, "give me your Linen Cloth" the cloth. Destroying items, giving gold or
  abandoning quests asks with a Yes/No popup first.
- Standing orders keep running: collect 10 Wolf Pelts, watch out for Peacebloom or a rare, "only I pull",
  "remind me of my trainer in 20 minutes". The **Standing orders** window (`/pborders`) shows them all.
- They remember what you tell them and what you went through together (right-click → **Memories**), and how
  you talk to them changes their affection.
- They offer help on their own – water when your mana runs low, bandages from your cloth, a better item they
  found, a trip to town when the bags are full of junk – with a Yes/No popup.
- Short orders in group chat or whispers are carried out at once, even without Claude: "stay", "follow",
  "come here", "leave the group for 30 minutes", "share the quest …" or "trade me".
- They speak up on their own: when a fight gets tight, when they like your new armor, when the gold for the
  flight runs short.
- While you are offline they practice their profession or gather in the wild. Once per game day they send
  you a parcel by mail.
- One click on **Summon Companions** brings the whole group to you, wherever they are.

## Combat with a plan

- Roles sort themselves out by talents and gear: tank, healer, damage.
- Companions read the server's real threat, mark targets, interrupt spells and hold enemies with Polymorph,
  Sap or traps without breaking the crowd control by accident.
- Pulls are planned: ready check, pulls around a corner, patrols in view, area damage when it pays off, and a
  retreat before everything falls apart.
- Healers pick spell and rank by the damage that really comes in and by the mana the fight still needs.
  Melee stand behind the target, ranged spread out.
- They look out for you: a beast you want to tame as a hunter stays alive; as a stealthed rogue you get your
  opener; a camp you sneak around stays undisturbed.
- Hunter and warlock pets fight along, hold back on pulls and travel with the group.

## Dungeons

- The tank leads the group along precomputed paths to the bosses, opens doors by key, lever or
  conversation, and asks you at forks.
- Checked through: Ragefire Chasm, The Deadmines, Wailing Caverns, Shadowfang Keep, Blackfathom Deeps,
  The Stockade, Gnomeregan, Razorfen Kraul, Scarlet Monastery, Razorfen Downs, Zul'Farrak and Maraudon.
- Tactics of their own for bosses with special mechanics, such as Edwin VanCleef, Mekgineer Thermaplugg,
  Mograine and Whitemane, the pyramid event in Zul'Farrak and Darkmaster Gandling.

## Quests

- Share a quest and your companions accept it. If their quest log is full, they make room by turning in
  quests you have already completed.
- They collect their quest items with you: quest drops fall for everyone in the group who needs them, or
  for nobody. Rogues pick pockets for what their quest asks for, and companions follow you on class quests –
  also at the matching quest giver of another capital.
- The world map shows your companions' objectives with icons for kill, loot and use, and a "?" where a
  companion can turn a quest in.
- Abandon a quest and your companions tell you who else has it, and drop it too if you like.

## Life in the world

- Helpers for everything that is tedious alone: bank, auction house (fully stocked), repairs, mail, flight
  points, class and profession trainers, a crafter and a looter.
- A shop for gold, professions that grow with your companions, and supplies that refill themselves:
  ammunition for hunters, food and water from the mage.
- Experience, gold and rested rates are set in the launcher.

## In the client: the PartyBot addon

A window for each companion with gear, bags, bank, talents and quests, a conversation window with clickable
answers, a threat meter and group portraits.

- **Team bags** next to your own: with some affection you may look into your companions' bags, later move
  items too. One button sorts their bags and merges stacks.
- **Better gear at a glance:** a green arrow marks items in your bags that are better for your class and role
  than what you wear. The tooltip names the gain, also for quest rewards, loot and links.

## The launcher

<table>
  <tr>
    <td width="50%"><img src="images/launcher-server.png" alt="Launcher, Server page: database, login server, world server, proxy and Claude chat with state and memory"></td>
    <td width="50%"><img src="images/launcher-client.png" alt="Launcher, Client page: best settings, Proton version, GameMode, MangoHud and the game's settings"></td>
  </tr>
  <tr>
    <td>Server, database and proxy start with one click; state and logs at a glance.</td>
    <td>Pick Proton, GameMode and MangoHud; "Best settings" looks at your PC and suggests fitting graphics values.</td>
  </tr>
  <tr>
    <td><img src="images/launcher-settings.png" alt="Launcher, Settings page: rates for experience, gold and rest"></td>
    <td><img src="images/launcher-setup.png" alt="Launcher, Setup page: client folder, Arctium, server address, addon, umu-run, Proton and Wine prefix checked"></td>
  </tr>
  <tr>
    <td>Rates for experience, gold and rest, and the pace of your companions.</td>
    <td>Setup checks everything and repairs what is missing: client, addon, map data, database.</td>
  </tr>
</table>

**Play** logs you straight in to your character list – no login screen, no password to type. On top of
that: create accounts, switch addons on and off, load map data or make it from your own 1.12.1 client, and
updates that download only the changed parts and back up your characters first. The launcher speaks English
and German.
