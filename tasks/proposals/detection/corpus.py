"""Short Discord-style chat lines for comparing language detectors. Written for this test, not taken from any server."""

ENGLISH = """just a moment please
see you later guys
nice play man
oh my god no way
anyone up for a match tonight
that was actually insane
bro what are you doing
i'm gonna grab food brb
who's hosting the lobby
can someone send the link again
that ref was blind fr
we lost again smh
good game everyone
did you see that goal
i can't believe he missed that
my internet is dying rn
wait what happened
lmao that's hilarious
hold on let me check
same here honestly
no idea tbh
what time is it there
are we playing ranked or casual
he's so bad at this game
that's a bold strategy
i'll be on in 10 min
mic is broken sorry
let's go again
who won the last one
nah i'm good thanks
sounds good to me
where did everyone go
that update ruined everything
my team keeps feeding
watch the replay
it's lagging so hard
happy birthday dude
congrats on the win
see you tomorrow then
can you hear me now
which server are you on
i need one more for the squad
that's not fair at all
please stop spamming
thanks for the help man
did anyone record that
the new map is pretty good
we should practice more
why is he always late
ok i'm back
let me know when you're ready
he left the game again
that was close
we got this
im so tired today
going to sleep night all
what do you mean
no worries at all
that's crazy man
keep it down please""".splitlines()

FOREIGN = {
    "es": """jajaja no manches, quién ganó
alguien quiere jugar esta noche
qué pasó con el partido
no puedo creer que perdimos
ya voy, dame un minuto
el árbitro estaba ciego
buena partida a todos
dónde están todos
me voy a dormir, buenas noches
eso fue increíble hermano""".splitlines(),
    "fr": """c'est ouf
quelqu'un veut jouer ce soir
on a encore perdu
j'arrive dans deux minutes
qui a gagné le match
je comprends rien à ce jeu
bonne nuit tout le monde
il est trop fort ce mec
attends je reviens
c'était trop bien hier""".splitlines(),
    "de": """wer will heute abend spielen
das war echt knapp
ich bin gleich wieder da
wir haben schon wieder verloren
gutes spiel an alle
was ist denn passiert
der schiri war blind
ich geh jetzt schlafen
das ist doch nicht fair
kannst du mich hören""".splitlines(),
    "pt": """alguém quer jogar hoje
que jogo foi esse
perdemos de novo mano
já volto, só um minuto
quem ganhou a partida
boa noite pessoal
não acredito nisso
o juiz tava cego
vamos jogar mais uma
tô com muito sono""".splitlines(),
    "it": """chi vuole giocare stasera
abbiamo perso di nuovo
torno subito ragazzi
chi ha vinto la partita
buonanotte a tutti
non ci posso credere
l'arbitro era cieco
bella partita ragazzi
dove sono tutti
che cosa è successo""".splitlines(),
    "id": """ada yang mau main malam ini
kita kalah lagi bro
tunggu sebentar ya
siapa yang menang tadi
selamat malam semuanya
aku tidak percaya ini
wasitnya buta banget
ayo main satu kali lagi
kamu lagi ngapain
aku mau tidur dulu""".splitlines(),
    "tl": """sino gusto maglaro mamaya
natalo na naman tayo
sandali lang ha
sino nanalo kanina
magandang gabi sa inyong lahat
hindi ako makapaniwala
ang galing mo talaga pre
tara laro ulit tayo
ano ginagawa mo ngayon
matutulog na ako""".splitlines(),
    "tl-taglish": """grabe ang lag ng server ngayon
sino mag-host ng lobby mamaya
ang bobo ng teammate ko kanina
tara na, game na tayo
wala akong mic ngayon pre
nag-crash na naman yung game
ang daya naman nung kalaban
sige, wait lang ako
panalo tayo kanina diba
pakisend ulit yung link""".splitlines(),
    "ru": """кто хочет поиграть вечером
мы опять проиграли
сейчас вернусь
кто выиграл матч
всем спокойной ночи
не могу поверить
судья слепой
давай ещё раз
что случилось
я иду спать""".splitlines(),
    "tr": """bu akşam oynayan var mı
yine kaybettik
hemen geliyorum
maçı kim kazandı
herkese iyi geceler
buna inanamıyorum
hakem kördü
bir tane daha oynayalım
ne oldu şimdi
uyumaya gidiyorum""".splitlines(),
    "nl": """wie wil er vanavond spelen
we hebben weer verloren
ik ben zo terug
wie heeft er gewonnen
welterusten allemaal
ik kan het niet geloven
de scheidsrechter was blind
nog een potje dan
wat is er gebeurd
ik ga slapen""".splitlines(),
    "pl": """kto chce dziś zagrać
znowu przegraliśmy
zaraz wracam
kto wygrał mecz
dobranoc wszystkim
nie mogę w to uwierzyć
sędzia był ślepy
gramy jeszcze raz
co się stało
idę spać""".splitlines(),
    "vi": """ai muốn chơi tối nay không
chúng ta lại thua rồi
đợi mình một chút
ai thắng trận vừa rồi
chúc mọi người ngủ ngon
không thể tin được
trọng tài bị mù à
chơi thêm một ván nữa
có chuyện gì vậy
mình đi ngủ đây""".splitlines(),
    "ja": """今夜誰か遊ぶ
また負けた
ちょっと待って
誰が勝ったの
みんなおやすみ""".splitlines(),
    "ko": """오늘 밤에 게임할 사람
또 졌어
잠깐만 기다려
누가 이겼어
다들 잘 자""".splitlines(),
    "zh-cn": """今晚有人玩吗
我们又输了
等我一下
谁赢了
大家晚安""".splitlines(),
    "ar": """مين يبي يلعب الليلة
خسرنا مرة ثانية
دقيقة وراجع
مين فاز
تصبحون على خير""".splitlines(),
}
