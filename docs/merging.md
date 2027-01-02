# Merge the work of two designers

Two people can change one level at the same time. Each of them works in their own branch,
and `wake level merge` puts the two versions together. It works with objects and fields and
not with lines of text. Where both changed the same field, it asks. It never writes over a
version that is not part of the merge.

This is for projects of the [scene builder](../studio/LEVELS.md). Projects of the
[asset browser](../assettool/README.md) have [their own command](#sounds-and-pictures) with the same rules.

```sh
blood build wake.main --release -o target/wake
```

## Use it with git

Commit the `.fwproject.json` file that Studio downloads. Tell git once for each clone how to
merge it, and commit the first line in `.gitattributes`:

```sh
echo '*.fwproject.json merge=fwlevel' >> .gitattributes
git config merge.fwlevel.name "Framewake level"
git config merge.fwlevel.driver "/path/to/wake level merge %O %A %B %A --replace"
```

`git merge` then merges levels too. If two people changed other things, there is nothing more
to do. If they changed the same thing, git stops. Your file is still your whole version, and
it opens in Studio. Git has all three versions:

```sh
git show :1:yard.fwproject.json > base.json
git show :2:yard.fwproject.json > ours.json
git show :3:yard.fwproject.json > theirs.json
wake level merge base.json ours.json theirs.json merged.json --preview look
```

The status is 1, and `merged.json` is not there. `look` has the three projects, `report.json`
and a picture of each scene with a conflict. Each thing in question has a yellow frame:

![One shelf in the base, in ours and in theirs. Each has a yellow frame.](merging-conflict.png)

The report names each conflict, the three values, and who changed how much. Choose one side for
each conflict. Then commit:

```sh
wake level merge base.json ours.json theirs.json yard.fwproject.json --replace \
    --take object/36/x=theirs --take object/36/width=theirs --take object/3/name=ours
git add yard.fwproject.json
git commit
```

A choice for something that is no conflict is refused, because it may be for an older version.
Open the result in Studio, and play it.

## Check the result

A merge without a conflict can still be wrong. One person makes a shelf longer, and the other
one moves the start of the player. Each version works, and in the merge the player is under the
shelf. Run the playtests of each side against the merge:

```sh
wake level check ours.json merged.json playtests-of-ours
wake level check theirs.json merged.json playtests-of-theirs
```

The status is 1 if a run that was won is lost now. The answer names the object that is in the
way. See [Check edits](../studio/LEVELS.md#check-edits-before-you-save-them). The report of the
merge also lists scenes under `blocked`. The player could start there in both versions and cannot
start in the merge.

## What is merged, and what asks

| Both versions have | The result |
| --- | --- |
| Changes to other objects or other fields | Both changes. |
| The same change | That change. |
| Two values for one field | A conflict, such as `object/36/x`. |
| One removed it, and the other changed it, put something into it, made a template of it or gave it another source | A conflict, such as `object/36`. Removed and unchanged goes away. |
| You keep a group that one removed | It stays with all that was in it, and with the groups around it. |
| You keep one thing from a group that one removed | The groups around it stay too. The other things in them go, if nobody changed them. |
| You keep a group, and let go a group in it | The nearest answer counts. The outer group stays, and the inner one goes with all in it. The other way round is refused. |
| You let a group go, and the other version had moved something into it | What both versions still have stays at its old place. What is only in that group goes too. |
| One moved a wall, and the other made it larger, and together it leaves the scene | A conflict for place and size together, `object/36/box`. |
| Each put one of two groups into the other | A conflict for the place of each. |
| New things | Both. In the order of a group, each stays behind the one that it followed. |
| New things with the same number | Both stay, and both get new numbers. `renumbered` lists them. |
| A source of linked copies and the copies | The copies follow the merged source. A value that a copy has of its own stays. |
| One detached a copy, and the other gave it a value or changed one that it had | A conflict, `link/11`. If it stays linked, it has only the values that somebody gave it. |

The order of the two versions does not matter. `merge base a b` and `merge base b a` give the
same bytes. Only "ours" and "theirs" in the report change places.

Some versions do not fit together, and no choice helps. One person changes what is in a template,
and the other one places a copy of it. `refused` says so, and nothing is written. Make one of the
changes again on top of the other version.

### Keep your numbers

Recordings know a scene and an object by their numbers. If both people used one number, neither
of their new things keeps it. So an older playtest never runs in the wrong scene, but it no longer
finds the right one. If one person removed the thing again, the other one keeps the number. Then the
check of the first one's playtest says Unknown and does not compare two scenes of two people. Give each person a range before they
start, and nothing gets another number:

```sh
wake level reserve yard.fwproject.json yard-ana.fwproject.json 10000
wake level reserve yard.fwproject.json yard-ben.fwproject.json 20000
```

After a merge the next number is the higher one of the two. Reserve again for the next round.

## One file for each region

A project can also be a folder. Each object at the top of a scene is a region. It has one file with
all that is in it, and each object has one line.

```sh
wake level split yard.fwproject.json yard
wake level join yard yard.fwproject.json
```

```text
yard/level.json            name, first scene, order of the scenes, next number, templates
yard/scenes/34/scene.json  name of the scene, and its regions in paint order
yard/scenes/34/35.json     object 35, what is in it, and the links of its copies
```

The same project always gives the same files. A change to one shelf is one changed line in one
file. So each region can have an owner. GitHub and GitLab read this from `CODEOWNERS`:

```text
/yard/scenes/1/   @your-team/ruins
/yard/scenes/34/  @your-team/steps
```

Commit either the folder or the one file, and not both. Studio opens the one file, so leave it out
of git if you commit the folder. `join` refuses a folder with a missing file, one file too many,
a number that is there twice, or the marks of a text merge.

Git merges a folder as text. That can stop where nothing is wrong, such as at the next number.
Let it stop, and let `wake` do the merge:

```sh
git merge --no-commit --no-ff their-branch
WAKE=/path/to/wake sh tools/merge_folder.sh yard
git commit
```

The script takes the three versions from git and not from the files with marks. It changes the folder
only if the merge is complete, and it takes `--take` like the command. Use it even if git did not
stop. Do not change or add files of the folder first. The script compares them with what git makes of
the two versions, and it stops if one is different. Then save your change somewhere else, and start
again with `git merge --abort`. It needs git 2.38. The files from before are in
the folder of git, and the script prints where. All inputs of `wake level merge` can be folders. The result has the form of ours.

## Sounds and pictures

An [asset project](../assettool/README.md) is a folder with `project.json` and `sources`. Commit
both. Merge three folders into a new one:

```sh
assettool merge base ours theirs merged
assettool sync merged
```

Files are told apart by their IDs. The path is one value. The content, the import settings, the
source, the licence and the attribution are one value together, so a sound never gets the licence of
another one. If one person changes the text of a licence, and the other one adds or changes a file
under it, `licence/MIT` asks which text holds. If both versions changed it, that is a conflict, such as `asset/2/revision`. Use
`--take asset/2/revision=theirs`. Each input of a pack is a value of its own. The status is 2 for a
conflict and 1 for an error. Two new files with the same ID are a conflict too. To keep both, give
one of them another ID first.

The command loads the result before it gives it its name. All three inputs stay as they are. Files
in `sources` that `project.json` does not name are not part of the merge.

## What to leave out of git

Commit what people make, and leave out what a program makes from it:

```text
target/
**/.assets.*
**/current
/look/
```

`.assets.*` and `current` are the builds of the asset browser. `sync` makes them again. If you
commit a level as a folder, also leave out its `.fwproject.json`. Keep playtests, `.fwrn`. A
program cannot make them again.

## If something fails

| What you see | What it means |
| --- | --- |
| Status 1 | Somebody has to choose, or the versions do not fit. Nothing was written but the preview. |
| Status 2 | A file is missing or damaged, a name is taken, or a write failed. |
| `"code":"inside"` | The result or the preview would go into the folder of a version. Choose a place outside. |
| `NAME.before-merge` | The computer stopped while a folder was replaced. This is the old folder, and it is whole. Move it back or delete it. |

A file is replaced in one step. A new folder is complete, and has been read again, before it gets
its name. `tools/merge_verify.py` does all of this with two branches and git, in both orders.
