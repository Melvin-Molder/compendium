"""Makes the demo's own LitRPG book, which was written for it: python make_book.py <folder>. Its rules are in series/night-baker.json."""
import zipfile,html,json,sys,os
D=sys.argv[1]
CH=[("The Oven at Midnight","""Ann Lee had burned the last tray of rolls when the letters appeared in the steam above the oven.
You have been chosen as a Baker of Hollow Street.
You are now a level 1 Baker!
You have learned Kneading!
Kneading (Level 1): Dough you work by hand rises 5% faster. Costs 1 Stamina per minute.
Strength: 6
Stamina: 8
Focus: 5
Charm: 4
She waved a towel at the words. They stayed where they were, pale and patient, until she had read them twice.
"You can see them too, then," said a voice from the flour sacks. A grey cat climbed out, white to the elbows. "Good. The last baker could not, and it went badly for him. My name is Pepper. I keep the mice honest."
Ann sat down on an upturned crate. She had rented the bakery on Hollow Street three days ago from Mr. Osric Vane, a thin man with a ring of iron keys, who had taken a year's rent in advance and would not say why the shop had stood empty for so long.
"What happened to the last baker?" she asked.
"Tobias Fenn," said Pepper. "He stopped baking at night. Hollow Street is only half asleep after midnight, and the half that is awake gets hungry. He closed his door on them, and in the morning there was no Tobias."
Something knocked on the shutter, low down, three times. Ann looked at the clock. It was one minute past twelve.
She put her last good roll on the sill. A small hand made of smoke took it, and left a copper button in its place. When she turned the button over there was a lantern stamped on the back.
Your Kneading skill is now level 2!
"There," said Pepper. "Now you are open for business." """),
("The Lantern Guild","""By the end of the week Ann had a jar of copper buttons and a line at the shutter every midnight.
You are now a level 3 Baker!
You have learned Oven Sense!
Oven Sense (Level 1): Passive. You know when anything in an oven within ten feet is done. Does not work on ovens you have not used before.
Your Kneading skill is now level 4!
Kneading (Level 4): Dough you work by hand rises 20% faster and does not tear. Costs 1 Stamina per minute.
Oven Sense told her when the crust was ready without opening the door. It felt like a warm hand on the back of her neck.
On Friday a woman came to the front door instead of the shutter. She wore a long yellow coat, and a brass lantern hung from her belt although it was not yet dark.
"Captain Mirela Stroud, of the Lantern Guild," she said. "We light the lamps on Hollow Street, and we count what comes out when they go out. You have been paid in our buttons, Miss Lee. We would like to know by whom."
Ann showed her the jar. Mirela counted forty-one buttons onto the counter and grew very quiet.
"These belonged to lamplighters," she said at last. "Every one of us sews a button like this inside the collar. Forty-one of us have gone missing in nine years."
Pepper stopped washing. Ann felt the cold come in under the door.
"They are not stolen, then," Ann said slowly. "They are what the smoke has left to pay with. I think your lamplighters are my customers."
Mirela put one button back in the jar and closed the lid with care. "Then please keep feeding them," she said, "until I can find out how to bring them home."
Strength: 7
Stamina: 11
Focus: 8
Charm: 6"""),
("A Loaf for the Landlord","""Mr. Vane came for the rent on Monday, although it had been paid for the year.
"I hear you bake at night," he said, and his keys clinked. "That was not in the agreement."
"It was not left out of it either," said Ann. She cut him a slice of honey loaf, because Pepper had told her that nobody can lie with honey on their tongue.
You have learned Honey Loaf!
Honey Loaf (Level 1): Recipe. Whoever eats a slice cannot tell a lie for one minute. Works once per person per day. Requires honey, flour and a warm oven.
Your Oven Sense skill is now level 3!
Oven Sense (Level 3): Passive. You know when anything in an oven within thirty feet is done, and you can feel any lit oven under the same roof.
Osric Vane chewed, and his face changed. "There is a second oven," he said, and clapped both hands over his mouth, but the words kept coming. "Under the cellar. Tobias Fenn found it. It burns lamplight instead of wood. I sold him the lanterns to feed it, and I told him not to ask where I got them."
He ran out without his hat. One of his iron keys lay on the counter, still swinging on its ring.
You are now a level 5 Baker!
Ann told Captain Stroud everything that same evening. Mirela listened with her hand on her lantern.
"If the oven burns lamplight, then it has burned my people's lanterns," she said. "A lamplighter without a lantern cannot find the way back. They turn to smoke. But a fire can be made to give back what it was fed, if the right person asks it."
"What sort of person?" said Ann.
Pepper looked at her for a long time. "A baker, obviously," said the cat."""),
("The Second Oven","""The key fitted a door behind the coal bin. Ann went first with a tray of dough, then Mirela with her lantern, then Pepper, who said that somebody ought to guard the stairs and came along all the same.
The second oven was as tall as a house. A cold yellow fire turned inside it, and in front of it, on a stool, sat an old man with flour in his beard.
"Shut the door," said Tobias Fenn. "You are letting the light out."
He had not been taken. He had stayed, year after year, feeding the fire with lanterns, because he was afraid of what would happen when it went out.
Ann rolled up her sleeves. She made the dough into forty-one small rolls and pressed a copper button into each.
You have learned Lantern Bread!
Lantern Bread (Level 1): Recipe. Bread baked around a keepsake holds a light for one hour. The light can be traded for one thing of equal worth.
Your Kneading skill is now level 7!
Kneading (Level 7): Dough you work by hand rises 35% faster, does not tear and can hold one small object without losing its shape. Costs 1 Stamina per minute.
Strength: 9
Stamina: 15
Focus: 14
Charm: 9
"You took their light," she told the oven, politely, as one speaks to a difficult customer. "I would like to buy it back. This is what I have."
The fire leaned out and looked at the rolls. Then it began to eat, and with each roll a lantern came rattling out onto the stones, lit.
You are now a level 8 Baker!
You have learned Bargain!
Bargain (Level 1): When you offer something you made yourself, the other side must hear the whole offer before refusing. Costs 10 Focus. Cooldown: one hour.
Behind them on the stairs somebody coughed. A young lamplighter stood there, made of rather less smoke than before, and Captain Stroud said his name, which was Edwin, and could not say anything else for some time."""),
("Morning on Hollow Street","""All the next night they came up the cellar stairs, one after another, and Ann gave each of them breakfast.
Your Lantern Bread skill is now level 3!
Lantern Bread (Level 3): Recipe. Bread baked around a keepsake holds a light until dawn. The light can be traded for one thing of equal worth, or used to lead one person home.
You are now a level 9 Baker!
Tobias Fenn sat in the corner with a blanket round his shoulders and learned to see the letters in the steam.
"They were there all along," he said. "I thought it was only steam."
Mr. Vane was found at the station with two suitcases full of brass. Mirela took his keys and gave the smallest one to Ann. It opened the front door, and nobody would ever ask her for rent again.
Pepper slept through all of it on the warm bricks.
At midnight there was no knock on the shutter. Ann waited a minute, then two. Then, from far below the second oven, something knocked back.""")]
x=lambda t:html.escape(t,quote=False)
P=os.path.join(D,"The Night Baker.epub")
with zipfile.ZipFile(P,"w") as z:
    z.writestr("mimetype","application/epub+zip")
    z.writestr("META-INF/container.xml",'<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="c.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
    for i,(t,b) in enumerate(CH,1):
        z.writestr(f"c{i}.xhtml",f'<html xmlns="http://www.w3.org/1999/xhtml"><head><title>{x(t)}</title></head><body><h1>{x(t)}</h1>'+"".join(f"<p>{x(l.strip())}</p>" for l in b.split("\n"))+"</body></html>")
    z.writestr("nav.xhtml",'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><body><nav epub:type="toc"><ol>'+"".join(f'<li><a href="c{i}.xhtml">{x(t)}</a></li>' for i,(t,_) in enumerate(CH,1))+"</ol></nav></body></html>")
    z.writestr("c.opf",'<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="i"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="i">night-baker</dc:identifier><dc:title>The Oven on Hollow Street</dc:title><dc:language>en</dc:language><meta property="belongs-to-collection" id="s">The Night Baker</meta><meta refines="#s" property="group-position">1</meta></metadata><manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'+"".join(f'<item id="c{i}" href="c{i}.xhtml" media-type="application/xhtml+xml"/>' for i in range(1,len(CH)+1))+'</manifest><spine>'+"".join(f'<itemref idref="c{i}"/>' for i in range(1,len(CH)+1))+"</spine></package>")
