# Play together on one machine

A server runs the game, and up to four people play in it. `netplay` is the part that
any small game can use: seats, keys, snapshots and a journal. `netplay/orchard` is a
game on top of it. People pick apples and throw them at each other.

It works offline. The server listens on `127.0.0.1` only, so no other machine can reach
it. There is no account, no lobby and no service.

## Try it

From the repository root:

```sh
blood build orchardcli.main --release -o orchard
./orchard server --port 4400 --ticks 1800 --journal session.fnj &
./orchard client --port 4400 --token 11 --ticks 1500 --views one.fnv &
./orchard client --port 4400 --token 12 --ticks 1500 --views two.fnv
wait
```

That takes 30 seconds. Each of the three is a program of its own. The clients play by
themselves: they see only what the server sends them. Now do the session again, without
a server or a client:

```sh
./orchard replay session.fnj one.fnv
./orchard show session.fnj 900
```

`replay` runs each tick again and compares all of it. Then it looks for the first tick
where the client did not show what the server had, and says how many snapshots it
compared. `show` prints the game at any tick.

For a bad line, give a server and a client `--delay 5 --jitter 6 --loss 100 --twice 50`.
Delay and jitter are ticks. Loss and twice are of 1,000 datagrams. `--old 50` sends an old
one again as often as that. Each program does
this to what it sends. `orchard lab` has the server, the clients and the line in one
process, and the same arguments give the same session each time:

```sh
./orchard lab --ticks 3600 --clients 4 --delay 5 --jitter 6 --loss 100
./orchard lab --ticks 1500 --spoil 900
```

The second one puts a mistake into its last client, which is also the one of `--views`.
The answer is `tick 903: score of person 1/1 is 12 on the client and 5 on the server`.

## Play it in a browser

```sh
mkdir -p target
blood build orchardweb --target wasm32-unknown-unknown --emit cdylib --release -o target/orchard.wasm
blood run webexport.main -- orchard
```

Open `target/orchard.html`. The server, two other people and the line are all in that
page, and it works offline.

![The orchard with a correction that is chosen: what was guessed and what the server had](orchard/web/orchard.png)

1. Choose **Play** and move with the arrow keys or WASD. Space throws.
2. Put **Delay each way** to 300 ms. You still move at once. The dashed ring is where the
   last snapshot has you.
3. Turn off **Guess ahead**. Now each key shows and sounds only after it went to the
   server and back.
4. Add jitter and loss, or go for the same apple as somebody else. Each wrong guess is in
   **Corrections**. Choose one to see what was guessed, what the server had, and how old
   your keys were when the answer came.
5. Choose **Replay the session**. It does all of it again from the journal, and no guess
   is in there.

## Who decides what

| | Decides |
| --- | --- |
| **A client** | Which keys it holds, for its own seat and for ticks that are still to come. Nothing else. |
| **The server** | Who sits where, which keys count in which tick, and when it makes keys up. |
| **The game** | What a tick does. It gets the game before it and one `Decision`, and nothing of the network. |

The order inside a tick is fixed. First people leave, and then people come. Then the keys
count, seat 0 first. The order in which datagrams arrive never changes what a tick does
with a decision. It can change the decision itself, and that is in the journal.

**Keys.** A client sends its keys for a tick before the server gets there, and sends the
last 16 ticks each time, so the next datagram has what a lost one had. If that comes in
time, nothing is lost. If not, the tick is over. The first keys for a tick count, and no
later ones. If no keys came, a person goes on with the last ones for 6 ticks and then lets
go.

**Lead.** Each snapshot says how many ticks early the newest keys came, and how many keys
came too late so far. The client takes a longer lead if they came less than 2 ticks early,
or if more were late and they came less than 8 ticks early. Then it waits for 20 accepted
snapshots, normally a second, to see what that did. Keys can still be late in that time.
It takes a shorter lead only after 20 in which all keys came more than 8 ticks early. On a
line where the delay jumps by more than that, some keys stay late.

**Names.** A thing has a slot and the number of times that the slot was used, such as
`person 1/2`. Each machine has the same name for it. Who takes the seat of someone who
left is a new person. An apple that is still in the air from the one before gives them
no points.

**Snapshots.** Every 3 ticks each client gets what changed since the last snapshot that
it said it had. A new client gets everything. Each snapshot has a seal of all its rows.
If a client gets another seal, it notes the tick and asks for everything again.

**Coming and going.** A question for a seat changes nothing. The server answers it with a
session, and the first keys with that session take the seat. So a question that comes late
or twice cannot bring somebody back who left, and cannot take a seat from its owner. The
keys of an earlier start cannot do that either.

| What happens | What the server does |
| --- | --- |
| A client comes late | It gets the next free seat and the whole game. |
| A client says goodbye | The person goes in the next tick. It says so five times, as one can be lost. |
| Nothing comes for 90 ticks | The client is away. The person stands still, and the others can still hit them. |
| The client comes back, also as a new program | With the same token it gets the same person. Datagrams from before do not count any more. |
| Two programs use one token | The one that asked last has the person. The other one asks again after two seconds, and takes it back. |
| Nothing comes for 600 ticks | The person goes, and the seat is free. |
| A fifth client, or one with other rules | It is refused, and it hears why. It hears that again with each of its keys. |

## Guess ahead

The keys of a client go to the server and back before a snapshot shows them. So
[`predict.blood`](orchard/predict.blood) goes on from the newest snapshot with the keys
that were sent since then, by the same `Game.act` that the server runs. When a newer
snapshot comes, it throws that away and does it again from there.

| | |
| --- | --- |
| **What is guessed** | The own person, and all apples. An apple flies a known way. Everybody else stands where the last snapshot has them, as nobody knows their keys. |
| **What is not** | Where the next apple falls. Only the server has the seed. |
| **How far** | 64 ticks, a little over a second. If the newest snapshot is older, there is no guess, and the client shows that snapshot until the next one. |
| **Keys** | The client keeps those of the last 64 ticks, also from before its first snapshot and from a gap. Older ones are gone here. On the server, keys for a tick that is over never count, however late they come. |
| **Two people, one apple** | The server gives it to the nearest person, and to the lower seat if both are as near. Both can have guessed that it is theirs. One of them loses it again with the next snapshot. |
| **A name for a guess** | A thrown apple has a name above 30,000 uses until the server names it. No server gives such a name. It lasts only until the next snapshot, so do not keep it. |

**Corrections.** For each snapshot, the client compares its own person in that tick with
the one of the server, all 12 words. If they differ, `Ahead.notes` gets a `Correction`:
the tick, the last tick that was guessed by then, both rows, the first word that differs,
the keys, how long ago the client got them from the person (`age`, in its own ticks), and
how far the guess for the person jumped. `on` says if the guesses were turned on then. A
client that takes a longer lead leaves ticks out. Those have the keys from before them, and
their age. The newest 32 are kept. The person jumps in one tick. A game can smooth
that in its picture, but not in its state.

**Nothing counts twice.** Health, score and apples come from the snapshot each time, so a
hit that is done again is still one hit. A sound belongs to a number in the row: how many
apples somebody picked and threw, and how often they were hit. It plays when that number
goes past the last one that was heard. If a correction takes the number back, the sound
was wrong. That is counted, and the next one with that number plays. Nobody can unhear it.
After a gap without snapshots, a sound that was guessed before it does not come again.
Neither does one if somebody turns the guesses off or on before the answer comes. One
person makes at most 8 sounds of a kind in a tick, so numbers from a bad server cannot
make thousands.

**Nothing gets out.** A guess is in no packet, no journal and no file of views. Without
its guesses, a session is the same to the byte. A snapshot with rows that no game has,
such as four apples in a hand, is shown as it came, and not gone on from.

After each tick of the client:

```blood
client.step(keys,mut out)
for sound in ahead.follow(client,keys) { play(sound) }
draw(ahead.rows())
```

**Budget.** Each client keeps 7.8 kB, and none of it grows: the 40 rows of a snapshot, its
own person and its keys for 64 ticks, one game, and 32 corrections. Four more copies of
40 rows come and go in a tick. A snapshot can ask for at most 63 ticks again.
The time was measured near that:
four people, 29 ticks of delay each way, so each one meant up to 60 ticks again and a
new one. All of that, from the comparison to the sounds, took 10 to 16 µs in the middle of six
runs, and up to 28 µs for 99 of 100. A frame has 16,667 µs. In a real client on a good line it took
1.6 µs a tick in the middle and 9 µs for 99 of 100.

| Two minutes, each client | Guesses right | Ticks done again | Wrong sounds |
| --- | --- | --- | --- |
| 2 clients | 99.0% or more | 16,793 | 5 to 12 of 326 to 333 |
| 4 clients | 99.4% or more | 16,793 | 5 to 9 of 365 to 370 |
| 4 clients, bad line | 99.5% or more | 34,715 to 36,700 | 6 to 13 of 320 to 328 |

## Use it in your game

Put your game into rows. A row has a name and twelve whole numbers of 16 bits, and there
are 40 rows at most, so the whole game fits into one datagram of 1,200 bytes.

```blood
let d = server.decide()                       // who leaves, who comes, all keys
game.step(d)                                  // your rules, and nothing else
journal.ticks.push(netplay.Noted { decision: d, seal: game.seal() })
server.publish(game.rows(),mut mail)          // what to send, and where
```

Give `netplay.client` a number that is another one each time your program starts, such as
the time. The answer to an earlier start does not count then.

Give `server.receive` and `client.receive` each datagram that comes in, and send what
they ask for. `netplay` has no socket and no clock, so a test can do all of this on a
[line](link.blood) that is the same each time. [`lab.blood`](orchard/lab.blood) is such a
host, and [`main.blood`](orchard/cli/main.blood) has the real sockets.

Everything that a tick needs must be in the state that you seal: hidden counters too, and
where chance comes from. The orchard gets each new apple from the seed and the tick, so
there is no stream of chance to save.

## Replay

The journal has the rules, the seed, and for each tick the decision and a seal of the
whole game: 14 bytes a tick, 50 kB a minute. It is written when the server ends. If the
server is killed, there is no journal. A file that is damaged, or that has a decision
that no server makes, is refused.

It replays with the rules that made it. Change `RULES` with any rule: clients and journals
with the old number are refused then. If a tick does not come out as it was, `replay` gives
that tick and compares no client after it, and `show` shows nothing from there on.

A file of views has the rows of each snapshot that one client showed. If two came in the
same tick, it showed the newer one. The comparison covers these ticks only, one in three on
a good line. A difference that it found stays one, whatever comes later. Without one, and
with snapshots that it could not compare, the answer is `unknown`.

## Costs

One Linux x86-64 virtual machine, 12 shared cores, release build, seed 7, 7,200 ticks
(two minutes of play). `verify.py` prints all of this.

| | Game, middle / 99 of 100 | All | Up, each client | Down, each client | Largest datagram |
| --- | --- | --- | --- | --- | --- |
| 2 clients | 0.13 / 0.23 µs | 3.6 µs | 1.1 / 1.1 kB/s | 1.1 / 1.1 kB/s | 187 bytes |
| 4 clients | 0.17 / 0.33 µs | 6.5 µs | 1.1 / 1.1 kB/s | 1.3 / 1.3 kB/s | 151 bytes |
| 4 clients, bad line | 0.17 / 0.29 µs | 13.3 µs | 1.1 / 1.1 kB/s | 1.9 / 1.9 kB/s | 203 bytes |

`Game` is the rules alone. `All` is the server, its clients with their guesses, the line
and the seals of all of them in one process, divided by the ticks. In the real server a
tick took 23 µs in the middle and 95 µs for 99 of 100, with the sockets. The line has two
numbers: what was sent, and what came, with lost and doubled datagrams. Bytes are the
contents. On a wire each datagram has 28 more. The bad line has 5 ticks of delay, up to 6
more, 10% loss, and 5% each of doubled and of old datagrams.

## What was tried, and what was not

[`verify.py`](verify.py) starts real programs and kills some. It replays the journal and
compares the views for two clients over 15 seconds, a bad line in both directions, a late
client, a goodbye, a killed client that comes back, one that does not, a flood of rubbish
from another program and a mistake in a client. For five clients at once, a port that is
taken and damaged files it looks at the answers only. It also replays a session with the
network turned off, if the machine lets a program do that. The tests in Blood have the
same cases and up to 40% loss on a line that is the same each time. They also compare each
guess with a replay of the journal, count each sound of each person, and send a client
rows that no server has.

```sh
python3 netplay/verify.py ./orchard
```

- **Only one machine.** Nothing was sent over a real network, and the server has no way
  to listen on one. Datagrams are not encrypted. A token is a number that you choose, and
  anyone on this machine who knows it can take that seat.
- **Others are late.** You see everybody else as the last snapshot has them. An apple that
  you throw at somebody who moves can miss them on the server and hit them in your guess.
  The server does not look back at what you saw.
- **The picture.** The page shows a correction as a jump, and moves others in steps of
  three ticks.
- **The clock.** The server makes up ticks that it missed, and says how late it was.
- **Linux only.** Nothing was tried on Windows, macOS or ARM.
