"""Original, concise reference notes. Scripture references identify narrative sources.
Dates are approximate, and the narrative itself is not presented as independent archaeological evidence.
"""
from .core import BOOKS, book_id, norm, BibleError

# Ordered by the 66-book Protestant canon. Authorship and composition dates are
# intentionally not asserted where traditions and modern scholarship disagree.
_SUMMARIES = """
Creation, humanity's early stories, and the patriarchal families of Abraham, Isaac, Jacob and Joseph.
Israel's deliverance from Egypt, the covenant at Sinai, the law and construction of the tabernacle.
Priestly instruction, sacrifices, ritual purity, holy days and communal holiness.
Israel's wilderness journeys, censuses, rebellions and preparation to enter Canaan.
Moses' farewell addresses, a renewal of the covenant and instructions for life in the land.
Israel enters Canaan under Joshua; conquest narratives and allotments of land.
Cycles of conflict, deliverance and leadership in Israel before the monarchy.
Ruth's loyalty to Naomi and her marriage to Boaz, within the family line of David.
Samuel's leadership, Saul's kingship and David's rise.
David's reign, triumphs, failures and family conflicts.
Solomon's reign and temple, the division of the kingdom, and prophetic accounts including Elijah.
The divided kingdoms, Elisha, Assyrian conquest and the fall of Jerusalem to Babylon.
Genealogies and a retelling of David's reign emphasizing worship and temple preparations.
Solomon's temple and the kings of Judah, ending with exile and the prospect of return.
The return from exile, rebuilding the temple and religious reforms under Persian rule.
Nehemiah's rebuilding of Jerusalem's walls and communal reforms.
Esther's intervention at the Persian court to protect the Jewish people; the origin story of Purim.
A poetic exploration of suffering, justice, wisdom and the limits of human understanding.
Poems and prayers of praise, lament, trust, thanksgiving and worship.
Wisdom sayings about character, conduct, relationships and reverence for God.
Reflections on life's transience, work, enjoyment and the limits of human knowledge.
A collection of love poetry, read both literally and allegorically in different traditions.
Prophetic oracles of judgment and hope, set against Assyrian and Babylonian threats and the hope of restoration.
Prophetic warnings before Jerusalem's fall, accounts of conflict and promises of renewal.
Poetic laments over the destruction of Jerusalem.
Visions and prophetic messages addressed to exiles, including restoration and temple imagery.
Stories of Jewish faithfulness amid foreign rule and apocalyptic visions about kingdoms.
Prophecy using the imagery of marriage and family to address covenant faithfulness.
Locust devastation, communal repentance and the promise of the outpouring of God's spirit.
Prophetic criticism of exploitation, injustice and empty religious observance.
An oracle against Edom and a vision of restoration.
A prophet sent to Nineveh, exploring repentance, mercy and resistance.
Prophecy concerning justice, corruption, judgment and restoration.
Poetry announcing the downfall of Nineveh.
A dialogue about violence, justice and trusting God amid uncertainty.
Warnings of judgment and a vision of a restored community.
Encouragement to rebuild the temple after the return from exile.
Visions and prophetic messages connected with restoration, worship and future hope.
Prophetic disputes about worship, covenant loyalty and justice.
A Gospel presenting Jesus' teaching, ministry, death and resurrection, with emphasis on scripture fulfillment.
A concise Gospel emphasizing Jesus' actions, discipleship, suffering and resurrection.
A Gospel emphasizing mercy, outsiders, prayer and Jesus' journey to Jerusalem.
A Gospel organized around signs, extended teachings and Jesus' identity.
The early Christian movement from Jerusalem outward, including the missions of Peter and Paul.
Paul's letter about sin, grace, faith, Israel and life in Christian community.
Paul addresses disputes, worship, love, spiritual gifts and resurrection in Corinth.
Paul discusses reconciliation, generosity, suffering and his apostolic ministry.
Paul argues about faith, law and freedom in Christ.
A letter on unity, reconciliation, church life and Christian conduct.
A letter on joy, partnership, humility and endurance.
A letter on Christ's supremacy and practical Christian living.
Encouragement to a young church concerning holiness, endurance and hope.
A letter addressing perseverance and expectations about the day of the Lord.
Pastoral instruction about teaching, leadership and community life.
Pastoral encouragement to remain faithful in ministry and hardship.
Instructions for church leadership and ethical conduct.
A personal appeal concerning Onesimus, reconciliation and Christian fellowship.
An exposition of Christ's priesthood and covenant, encouraging persevering faith.
Practical teaching about trials, speech, partiality and faith expressed through conduct.
Encouragement to believers facing suffering, stressing hope and faithful conduct.
Warnings about false teaching and exhortations toward spiritual growth.
Teaching on fellowship, love, obedience and discernment.
A brief letter urging truth, love and discernment in hospitality.
A brief letter praising hospitality and addressing conflict within a community.
Warnings against destructive teaching and calls to faithfulness.
Apocalyptic visions, letters to seven churches, judgment and the hope of renewed creation.
""".strip().splitlines()
assert len(_SUMMARIES) == len(BOOKS) == 66
def book_note(name):
    n = book_id(name)
    return BOOKS[n-1], ("Old Testament" if n <= 39 else "New Testament"), _SUMMARIES[n-1]

# name | aliases (semicolon-separated) | description | biblical reading references
_PEOPLE = """
Adam|first man|In Genesis, the first human; the narrative describes life in Eden, disobedience and exile from the garden.|Genesis 2–3
Eve||In Genesis, the first woman; she is described as Adam's partner and the mother of Cain, Abel and Seth.|Genesis 2–4
Noah||In the flood narrative, Noah builds an ark; the account ends with a covenant and the sign of the rainbow.|Genesis 6–9
Abraham|Abram|Patriarch called to leave his homeland; the covenant promises descendants and blessing. Husband of Sarah and father of Isaac and Ishmael.|Genesis 12; 15; 17; 21–22
Sarah|Sarai|Abraham's wife and Isaac's mother; her story includes hospitality, the promise of a child and Isaac's birth.|Genesis 17–18; 21
Isaac||Son of Abraham and Sarah; husband of Rebekah and father of Esau and Jacob.|Genesis 21–28
Jacob|Israel|Son of Isaac; renamed Israel in Genesis. The twelve sons are associated with the tribes of Israel.|Genesis 25–35; 49
Joseph son of Jacob|Joseph; Joseph the patriarch|Jacob's son, sold by his brothers and taken to Egypt; the narrative tells of his rise to authority and reconciliation with his family.|Genesis 37–50
Moses||Leader and lawgiver in the Exodus narrative; confronts Pharaoh, leads Israel out of Egypt and receives covenant instruction at Sinai.|Exodus 2–20; Deuteronomy 34
Aaron||Moses' brother and spokesman, associated with Israel's priesthood and tabernacle worship.|Exodus 4; 28–29; Leviticus 8
Miriam||Sister of Moses and Aaron; a prophetess who leads celebration after the sea crossing.|Exodus 15:20–21; Numbers 12
Joshua||Successor to Moses; leads Israel into Canaan in the book bearing his name.|Numbers 27:18–23; Joshua 1–6
Deborah||A prophet and judge who summons Barak and participates in Israel's deliverance from Sisera.|Judges 4–5
Gideon||A judge whose story describes victory over Midian with a small force.|Judges 6–8
Samson||A judge whose narratives concern extraordinary strength, conflict with the Philistines and Delilah.|Judges 13–16
Ruth||A Moabite woman who remains with Naomi and marries Boaz; her story connects her to David's ancestry.|Ruth 1–4
Samuel||Prophet and judge involved in the transition to monarchy; anoints Saul and later David.|1 Samuel 3; 8–10; 16
Saul king|King Saul; Saul|First king of Israel in Samuel; his reign includes conflict with David.|1 Samuel 9–31
David|King David|The biblical king who makes Jerusalem a royal center. His story includes Goliath, his covenant, and major moral and family failures.|1 Samuel 16–17; 2 Samuel 5–12
Solomon|King Solomon|David's son, associated with wisdom, construction of the first temple and an account of royal decline.|1 Kings 3–11
Elijah||Prophet who challenges Baal worship under Ahab and Jezebel; associated with Mount Carmel and Elisha.|1 Kings 17–19; 2 Kings 2
Elisha||Successor to Elijah, whose accounts feature prophetic ministry and acts of healing and deliverance.|2 Kings 2–8; 13
Isaiah||Prophet associated with Jerusalem and messages of judgment, trust and hope.|Isaiah 1; 6; 36–39
Jeremiah||Prophet active in the period leading to Jerusalem's fall; speaks of judgment and a new covenant.|Jeremiah 1; 31; 39
Ezekiel||Priest and prophet among Judean exiles, known for symbolic visions and restoration imagery.|Ezekiel 1–3; 37; 40–48
Daniel||Central figure in stories of Jewish fidelity in foreign courts and visions of future kingdoms.|Daniel 1–6; 7–12
Esther|Hadassah|Jewish queen in the biblical Persian-court narrative who intercedes for her people.|Esther 2–9
Ezra||Scribe and priest associated with teaching the law following the exile.|Ezra 7–10; Nehemiah 8
Nehemiah||Persian royal official who leads the restoration of Jerusalem's walls in the biblical account.|Nehemiah 1–6
Mary mother of Jesus|Mary; Virgin Mary|Mother of Jesus; Luke describes the annunciation and her visit to Elizabeth, and the Gospels portray her at key events.|Matthew 1–2; Luke 1–2; John 19:25–27
Joseph husband of Mary|Joseph; Joseph of Nazareth; Joseph husband of mary|Mary's husband in Matthew and Luke; associated with Jesus' upbringing in Nazareth.|Matthew 1–2; Luke 2
John the Baptist|Baptist|Preacher associated with repentance and baptism in the Jordan; the Gospels describe his baptizing Jesus.|Matthew 3; Mark 1; Luke 3
Jesus Christ|Jesus; Christ; Jesus of Nazareth|Central figure of the New Testament. The Gospels recount his ministry, teaching, crucifixion and resurrection; Christian traditions identify him as Messiah and Lord.|Matthew–John; 1 Corinthians 15:3–8
Peter|Simon Peter; Cephas|One of the Twelve; portrayed as a leading disciple and an early leader in Acts.|Matthew 16; John 21; Acts 2–12
Andrew||Brother of Peter and one of the Twelve; John describes him bringing Peter to Jesus.|John 1:35–42; Matthew 4:18–20
John apostle|John; John the Apostle|A son of Zebedee and one of the Twelve; appears with Peter and James in the Gospel narratives.|Mark 1:19–20; 9:2; Acts 3
James son of Zebedee|James the Apostle; James|One of the Twelve and brother of John; Acts recounts his death under Herod.|Mark 1:19–20; Acts 12:1–2
Mary Magdalene|Magdalene|Follower of Jesus; the Gospels name her among witnesses to his death and the empty tomb.|Luke 8:1–3; John 19–20
Paul apostle|Paul; Saul of Tarsus; Apostle Paul|Former persecutor of Christians who becomes a missionary; Acts describes his conversion and travels, and many New Testament letters bear his name.|Acts 9; 13–28; Galatians 1
Barnabas||Early Christian missionary and associate of Paul, described as encouraging and generous.|Acts 4:36–37; 9:26–27; 13–15
Stephen||Early Christian witness whose death is narrated in Acts.|Acts 6–7
Timothy||Paul's younger coworker associated with church ministry and two pastoral letters.|Acts 16:1–5; 1 Timothy 1; 2 Timothy 1
Pontius Pilate|Pilate|Roman prefect of Judaea during the Gospels' account of Jesus' trial and crucifixion.|Matthew 27; Mark 15; John 18–19
Herod the Great|King Herod; Herod|Ruler of Judaea in the late first century BCE; Matthew places Jesus' birth during his reign. Other New Testament Herods are distinct persons.|Matthew 2; Luke 1:5
Nebuchadnezzar II|Nebuchadnezzar|Neo-Babylonian king associated with the conquest of Jerusalem and Judean exile.|2 Kings 24–25; Daniel 1–4
Cyrus the Great|Cyrus|Persian ruler who captured Babylon in 539 BCE; Ezra connects his reign with permission to rebuild the temple.|Ezra 1; Isaiah 45:1
"""
_PLACES = """
Eden|Garden of Eden|Garden in Genesis' creation narrative; its identification with a specific modern site is uncertain.|Genesis 2–3
Ur|Ur of the Chaldees|City associated with Abraham's family in Genesis; the proposed geographical identification is debated.|Genesis 11:27–31
Canaan||Ancient region in the eastern Mediterranean, associated with Israel's ancestral promises and settlement narratives.|Genesis 12; Joshua 1
Egypt||Nile Valley kingdom; major setting of Joseph and Exodus narratives and part of the region's historical background.|Genesis 41; Exodus 1–14
Mount Sinai|Sinai; Horeb|Mountain associated with the covenant and Moses' reception of the law. Its precise historical location is debated.|Exodus 19–20; Deuteronomy 5
Jericho||Ancient settlement in the Jordan Valley; appears in Joshua and Gospel narratives.|Joshua 6; Luke 19:1–10
Jerusalem|Zion|Royal and religious center in the biblical narratives; site of the temples, much prophetic tradition and central Gospel events.|2 Samuel 5; 1 Kings 8; Luke 19–24
Bethlehem||Town associated with Ruth, David and the birth of Jesus in Matthew and Luke.|Ruth 1–4; 1 Samuel 16; Matthew 2; Luke 2
Nazareth||Town in Galilee associated with Jesus' upbringing and teaching.|Luke 1:26; 4:16–30
Galilee||Northern region central to many Gospel accounts of Jesus' ministry and disciples.|Matthew 4:12–25; Mark 1
Sea of Galilee|Lake of Gennesaret; Sea of Tiberias|Freshwater lake in northern Israel; fishing and several Gospel narratives take place there.|Luke 5:1–11; John 6
Jordan River|Jordan|River associated with entry into Canaan and the baptism of Jesus.|Joshua 3; Matthew 3
Samaria||Ancient northern kingdom's capital and later a regional name; it also appears in the New Testament.|1 Kings 16:24; 2 Kings 17; John 4
Babylon||City in Mesopotamia, in present-day Iraq; capital of the Neo-Babylonian Empire and associated with Judean exile.|2 Kings 24–25; Psalm 137; Daniel 1
Nineveh||Ancient Assyrian city near modern Mosul in Iraq; the setting of Jonah and the subject of Nahum.|Jonah 1–4; Nahum 1–3
Damascus||Ancient city in modern Syria, associated with Paul's conversion and early Christian activity.|Acts 9:1–25
Antioch|Antioch of Syria|Early Christian missionary center near present-day Antakya in Türkiye; distinct from Pisidian Antioch.|Acts 11:19–26; 13:1–3
Ephesus||Ancient city in western Anatolia, associated with Paul's ministry and one of Revelation's seven churches.|Acts 19; Revelation 2:1–7
Corinth||Greek city associated with Paul's mission and letters to the Corinthians.|Acts 18; 1–2 Corinthians
Philippi||City in ancient Macedonia, setting of Paul's imprisonment and associated with his letter to the Philippians.|Acts 16; Philippians
Rome||Capital of the Roman Empire, destination of Paul in Acts and addressee of Romans.|Acts 28; Romans 1
Patmos||Aegean island identified by Revelation as the location of John's visions.|Revelation 1:9
Bethany||Village near Jerusalem associated with Lazarus, Martha and Mary in the Gospel accounts.|John 11–12
Capernaum||Settlement near the Sea of Galilee, frequently mentioned in accounts of Jesus' ministry.|Matthew 4:13; Mark 1:21–34
Mount of Olives|Olivet|Ridge east of Jerusalem associated with Jesus' teaching and final days in the Gospel narratives.|Matthew 24; Luke 22; Acts 1
"""
_EVENTS = """
Creation||Biblical narrative; no historical date assigned.|Genesis opens with accounts of creation and human origins.|Genesis 1–2|
Flood|Noah's flood|Biblical narrative; date and historicity debated.|The flood narrative recounts the ark, disaster, survival and a covenant.|Genesis 6–9|
Patriarchs|Abraham; Patriarchal period|Biblical narrative; chronology uncertain.|The stories of Abraham, Isaac and Jacob establish Israel's ancestral family traditions.|Genesis 12–36|
Exodus|Exodus from Egypt|Biblical narrative; date and historical reconstruction debated.|Moses leads Israel out of Egypt toward Sinai in the biblical account.|Exodus 1–20|
Wilderness|Wilderness journey|Biblical narrative.|Israel journeys in the wilderness before entering Canaan.|Numbers; Deuteronomy|
Settlement|Conquest of Canaan|Biblical narrative; archaeological interpretation disputed.|Joshua and Judges describe Israel's entry, settlement and conflicts.|Joshua; Judges|
Monarchy|United monarchy|Biblical narrative; historical extent debated.|Samuel and Kings describe the reigns of Saul, David and Solomon.|1 Samuel 8–31; 2 Samuel; 1 Kings 1–11|
Divided kingdom|Kingdoms of Israel and Judah|Iron Age; biblical and historical context.|Kings describes a northern Israelite kingdom and a southern kingdom of Judah.|1 Kings 12; 2 Kings|met
Assyrian conquest|Fall of Samaria|c. 722 BCE; historical context.|The Neo-Assyrian Empire ended the independence of the northern kingdom of Israel.|2 Kings 17|phoenicia
Babylonian exile|Fall of Jerusalem; First Temple destruction|587/586 BCE; historical context.|Babylonian conquest ended Judah's monarchy, destroyed the temple and led to deportation.|2 Kings 25; Lamentations|met
Return from exile|Cyrus decree; Persian period|After 539 BCE; historical context.|Persian rule followed Cyrus's capture of Babylon. Ezra describes the return and rebuilding of the temple.|Ezra 1–6|cyrus
Restoration|Rebuilding Jerusalem|Persian-period biblical narrative.|Nehemiah describes rebuilding Jerusalem's walls; Ezra describes covenant renewal.|Nehemiah 1–8|
Birth of Jesus|Nativity|Gospel narrative; exact date uncertain.|Matthew and Luke recount Jesus' birth; details differ between the accounts.|Matthew 1–2; Luke 1–2|
Ministry of Jesus|Jesus ministry|First century CE; Gospel narrative.|The Gospels recount Jesus' teaching, healings, parables and disciples.|Matthew–John|
Crucifixion|Passion|First century CE; Gospel narrative.|The Gospels place Jesus' execution under Pontius Pilate; death by crucifixion is central to the accounts.|Matthew 27; Mark 15; Luke 23; John 19|
Resurrection|Easter|Gospel testimony and Christian belief.|The Gospels and Paul describe Jesus' resurrection and appearances after death.|Matthew 28; Luke 24; John 20–21; 1 Corinthians 15|
Pentecost||New Testament narrative.|Acts describes the coming of the Holy Spirit and Peter's address in Jerusalem.|Acts 2|
Paul's missions|Missionary journeys; Paul missions|First century CE; New Testament narrative.|Acts traces Paul and coworkers through the eastern Mediterranean and eventually Rome.|Acts 13–28|
"""
_TERMS = """
Covenant||An agreement or solemn commitment; biblical covenants frame relationships involving God and individuals or communities.|Genesis 9; 15; Exodus 19; Jeremiah 31:31
Messiah|Christ|Anointed one. Messiah derives from Hebrew; Christ is the corresponding Greek title. Christian readers identify Jesus as the Messiah.|Daniel 9:25; John 1:41
Gospel||Good news; in the New Testament it refers to the proclamation about Jesus, and also names the four Gospel books.|Mark 1:1; 1 Corinthians 15:1–4
Grace||Favor or generosity; theological usage varies across biblical contexts and Christian traditions.|Ephesians 2:8–9; Romans 3:24
Faith||Trust, confidence or faithfulness, depending on context and translation.|Hebrews 11:1; James 2:14–26
Repentance|Repent|Turning from wrongdoing or changing one's mind and conduct.|Jonah 3; Mark 1:15; Acts 2:38
Atonement||Reconciliation or restoration of relationship; associated with sacrificial language and later theological interpretation.|Leviticus 16; Romans 5:11
Redemption||Release or deliverance, often expressed through the imagery of payment or rescue.|Exodus 6:6; Ephesians 1:7
Salvation||Rescue or deliverance; in different passages this may refer to physical deliverance, spiritual renewal or ultimate hope.|Exodus 14:13; Romans 10:9
Amen||An expression of affirmation, commonly understood as truly or so be it.|Deuteronomy 27:15–26; Revelation 22:21
Sabbath||A day of rest associated with the seventh day and covenant instruction.|Genesis 2:2–3; Exodus 20:8–11
Passover|Pesach|Jewish festival commemorating deliverance from Egypt in Exodus.|Exodus 12; Deuteronomy 16
Pentecost|Shavuot; Feast of Weeks|Festival of weeks; Acts places the descent of the Holy Spirit at Pentecost.|Leviticus 23:15–21; Acts 2
Parable||Illustrative story or comparison used to teach; many appear in Jesus' Gospel teaching.|Matthew 13; Luke 15
Disciple||A learner or follower of a teacher; often refers to followers of Jesus.|Matthew 4:18–22; John 8:31
Apostle||One sent or commissioned; used in the New Testament of the Twelve, Paul and other messengers.|Luke 6:13; Galatians 1:1
Prophet||Person portrayed as delivering a divine message; biblical prophecy may include warning, instruction and hope, not only prediction.|Deuteronomy 18:18; Jeremiah 1
Pharisees||A Jewish movement in the Second Temple period; Gospel accounts describe debates involving Pharisees and Jesus.|Matthew 23; Acts 23:6–9
Sadducees||A Jewish group associated with priestly and elite circles in the Second Temple period; Acts contrasts their beliefs with the Pharisees.|Acts 23:6–9
Synagogue||Gathering or place of Jewish worship, instruction and communal life.|Luke 4:16–21; Acts 13:14–16
Tabernacle||Portable sanctuary described in Exodus, with ritual objects and instructions for worship.|Exodus 25–31; 35–40
Ark of the Covenant|Covenant ark|Sacred chest associated with the covenant tablets and sanctuary; distinct from Noah's ark.|Exodus 25:10–22; Joshua 3
Torah|Pentateuch; Law|Instruction or law; commonly refers to the first five books of the Hebrew Bible.|Genesis–Deuteronomy
Canon||Collection of texts recognized as scripture by a religious community; traditions differ in scope and arrangement.|See book lists; this plugin uses the 66-book Protestant collection.
Beatitudes||A series of blessings in Jesus' teaching, especially Matthew's Sermon on the Mount.|Matthew 5:3–12; Luke 6:20–23
Psalm||A sacred song or poem; the biblical Psalms include praise, lament and prayer.|Psalms
Hallelujah||A Hebrew expression praising the LORD, used especially in psalms and Revelation.|Psalms 146–150; Revelation 19:1–6
"""
HISTORICAL_SOURCES = {
    "met":"https://www.metmuseum.org/toah/ht/04/wae",
    "phoenicia":"https://www.metmuseum.org/exhibitions/listings/2014/assyria-to-iberia/blog/posts/phoenicia-and-the-bible",
    "cyrus":"https://www.metmuseum.org/exhibitions/listings/2013/cyrus-cylinder",
}
def parse_records(text):
    return [line.split("|") for line in text.strip().splitlines()]
CATALOG = {k:parse_records(v) for k,v in (
    ("person",_PEOPLE),("place",_PLACES),("event",_EVENTS),("dictionary",_TERMS))}
def find_entry(category, term):
    rows = CATALOG[category]
    q = norm(term)
    if not q:
        return rows
    exact = [x for x in rows if q in {norm(x[0]),*(norm(a) for a in x[1].split(";") if a)}]
    if exact:
        return exact
    return [x for x in rows if q in norm(x[0]) or q in norm(x[1])]

TOPICS = {
    "faith": ("Faith and trust", "Hebrews 11:1; Romans 5:1; James 2:17; Proverbs 3:5"),
    "hope": ("Hope and endurance", "Romans 15:13; Psalm 42:11; Hebrews 10:23; Romans 12:12"),
    "love": ("Love of God and neighbor", "Matthew 22:37–39; 1 Corinthians 13:4–7; 1 John 4:7–8"),
    "forgiveness": ("Forgiveness and reconciliation", "Matthew 6:14–15; Ephesians 4:32; Colossians 3:13"),
    "wisdom": ("Wisdom and discernment", "Proverbs 3:5–7; James 1:5; Proverbs 9:10"),
    "prayer": ("Prayer", "Matthew 6:9–13; Philippians 4:6–7; 1 Thessalonians 5:17"),
    "peace": ("Peace", "John 14:27; Philippians 4:7; Matthew 5:9"),
    "strength": ("Strength and courage", "Isaiah 40:31; Joshua 1:9; Psalm 46:1"),
    "grace": ("Grace", "Ephesians 2:8–9; Romans 3:24; Titus 2:11"),
    "justice": ("Justice and mercy", "Micah 6:8; Amos 5:24; Matthew 23:23"),
    "humility": ("Humility", "Philippians 2:3–5; James 4:6; Proverbs 22:4"),
    "patience": ("Patience and endurance", "James 1:2–4; Romans 5:3–4; Galatians 5:22"),
    "creation": ("Creation", "Genesis 1; Psalm 19:1; John 1:1–3"),
    "comfort": ("Comfort in trouble", "Psalm 23; Matthew 11:28; 2 Corinthians 1:3–4"),
}
# Neutral literary notes, not a copyrighted commentary or a doctrinal ruling.
CONTEXT_NOTES = {
    (1,1): ("Creation narrative", "Genesis opens with a structured account of creation and the ordering of the world. The following chapters turn to human life and relationships."),
    (19,23): ("Psalm of trust", "The poet uses shepherd and host imagery to express trust in God's care amid danger."),
    (20,3): ("Wisdom instruction", "This section presents advice about trust, generosity, correction and the pursuit of wisdom."),
    (23,40): ("Comfort and renewal", "The chapter opens with consolation and contrasts human frailty with divine power; the closing verses speak of renewed strength."),
    (40,5): ("Sermon on the Mount", "The chapter starts with blessings and continues with teachings on discipleship, law, relationships and love of enemies."),
    (40,6): ("Sermon on the Mount", "Jesus discusses giving, prayer, fasting, material priorities and anxiety."),
    (43,1): ("Gospel prologue", "John introduces the Word, light and life, and then narrates the testimony of John the Baptist."),
    (43,3): ("Conversation with Nicodemus", "The chapter addresses spiritual birth, belief, divine love and the contrast between light and darkness."),
    (43,14): ("Farewell discourse", "Jesus speaks to the disciples about departure, relationship with the Father, the promised Advocate and peace."),
    (45,8): ("Life in the Spirit", "Paul discusses life in the Spirit, suffering, hope, prayer and confidence in God's love; verses 28–39 develop assurance amid hardship."),
    (46,13): ("Love in Christian community", "Between discussions of spiritual gifts, Paul describes love as indispensable to the community."),
    (50,4): ("Closing exhortations", "Paul urges unity, rejoicing, prayer, contentment and thanksgiving for support from the Philippians."),
    (58,11): ("Faith and exemplars", "The author surveys figures from Israel's scriptures as examples of faith and endurance."),
    (62,4): ("Discernment and love", "The letter connects testing spiritual claims with mutual love and confession concerning Jesus."),
    (66,21): ("Renewed creation", "The concluding vision describes a new heaven and earth and the New Jerusalem in symbolic language."),
}
