# Play together on one machine

A server runs the game, and up to four people play in it. `netplay` is the part that
any small game can use: seats, keys, snapshots and a journal. `netplay/orchard` is a
game on top of it. People pick apples and throw them at each other.

It works offline. The server listens on `127.0.0.1` only, so no other machine can reach
it. There is no account, no lobby and no service.

## Try it

From the repository root:

```sh
blood build orchard.main --release -o orchard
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

The second one puts a mistake into its last client, which is also the one of `--views`. The answer is
`tick 903: score of person 1/1 is 12 on the client and 5 on the server`.

There is no window. A page that shows a session is the work of
[#426](https://github.com/danjdewhurst/framewake/issues/426).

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
or if more were late and they came less than 8 ticks early. Then it waits for a second to
see what that did, and keys can still be late in that second. It takes a shorter lead only
after a second in which all keys came more than 8 ticks early. On a line where the delay
jumps by more than that, some keys stay late.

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

## Use it in your game

Put your game into rows. A row has a name and ten whole numbers of 16 bits, and there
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
host, and [`main.blood`](orchard/main.blood) has the real sockets.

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
a good line. A difference that it found stays
one, whatever comes later. Without one, and with snapshots that it could not compare, the
answer is `unknown`.

## Costs

One Linux x86-64 virtual machine, 12 shared cores, release build, seed 7, 7,200 ticks
(two minutes of play). `verify.py` prints all of this.

| | Game, middle / 99 of 100 | All | Up, each client | Down, each client | Largest datagram |
| --- | --- | --- | --- | --- | --- |
| 2 clients | 0.13 / 0.21 µs | 2.0 µs | 1.1 / 1.1 kB/s | 1.1 / 1.1 kB/s | 167 bytes |
| 4 clients | 0.16 / 0.26 µs | 3.1 µs | 1.1 / 1.1 kB/s | 1.3 / 1.3 kB/s | 138 bytes |
| 4 clients, bad line | 0.17 / 0.27 µs | 8.4 µs | 1.1 / 1.1 kB/s | 1.8 / 1.8 kB/s | 220 bytes |

`Game` is the rules alone. `All` is the server, its clients, the line and the seals of
all of them in one process, divided by the ticks. In the real server a tick took 8 µs in
the middle and 66 µs for 99 of 100, with the sockets. The line has two numbers: what was
sent, and what came, with lost and doubled datagrams. Bytes are the contents. On a wire
each datagram has 28 more. The bad line has 5 ticks of delay, up to 6 more, 10% loss,
and 5% each of doubled and of old datagrams.

## What was tried, and what was not

[`verify.py`](verify.py) starts real programs and kills some. It checks every journal and
every view: two clients for 15 seconds, a bad line in both directions, a late client, a
goodbye, a killed client that comes back, one that does not, a flood of rubbish from
another program, a mistake in a client, a port that is taken and damaged files. It also
replays a session with the network turned off, if the machine lets a program do that. The tests in Blood have the same cases and
up to 40% loss on a line that is the same each time.

```sh
python3 netplay/verify.py ./orchard
```

- **Only one machine.** Nothing was sent over a real network, and the server has no way
  to listen on one. Datagrams are not encrypted. A token is a number that you choose, and
  anyone on this machine who knows it can take that seat.
- **Clients only watch.** A client shows what the server said, some ticks ago. It does not
  guess ahead, so a key shows only after it went to the server and back.
- **The clock.** The server makes up ticks that it missed, and says how late it was.
- **Linux only.** Nothing was tried on Windows, macOS or ARM.
