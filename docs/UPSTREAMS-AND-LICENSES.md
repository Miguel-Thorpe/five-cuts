# Upstream tools and their licenses

Read from each repository on GitHub on 2026-12-04. Star counts and licenses change; check again before a public release. This is a plain reading of the license files, not legal advice.

## Why this kit does not merge the repositories

The request was one repository that holds all of them. Four facts rule out copying their code in:

1. **OpenMontage is AGPL-3.0.** Code copied from it would put this whole kit under AGPL.
2. **openvid is PolyForm Noncommercial.** It may not be used for commercial work, and a lead magnet for a paid product is commercial work.
3. **lemo-opuscar uses its own mix of licenses.** Parts of it may not be redistributed.
4. **Four tools publish no license at all.** With no license, nobody but the author has the right to copy, change or redistribute the code.

So the kit is an orchestrator: one skill, one script, one lock file. The tools that allow it are installed beside the kit at a pinned commit, and each keeps its own license.

## Verdicts

| Tool | Stars | License | Verdict | Reason |
|---|---|---|---|---|
| heygen-com/hyperframes | 95,865 | Apache-2.0 | Use | The render engine most of the others build on. HTML in, the same MP4 out every time. Its hosted Studio app is separate and has a paid plan |
| kurbaitaev/ghost-editor | 1,115 | MIT | Use | The closest match to "raw take in, reel out". Picks the best take of each line. Needs an Apple silicon Mac and about 4 GB of disk. Its optional B-roll check sends frames to Google |
| nateherkai/herk-edit-kit | 3,383 | MIT | Use | 15 skills and 406 motion-graphics cards on HyperFrames. Its editing playbook is the best written guide in the set. 460 MB |
| openfilm/openfilm | 10,325 | MIT | Optional | A timeline you can point at and change by hand. Useful when one cut needs a manual fix |
| lemomo-ai/lemo-opuscar | 25,494 | Custom | Optional | Film styles for a launch or demo film. Installs as a Claude plugin. Never bundled |
| OpenMontageInc/OpenMontage | 85,564 | AGPL-3.0 | Not used | Copyleft, large, and it overlaps the three tools marked Use |
| CristianOlivera1/openvid | 3,062 | PolyForm Noncommercial | Not used | The license bars commercial use |
| Leonxlnx/earshot | 6,462 | None | Not used | No license published |
| shreyaskarnik/argo | 252 | None | Not used | No license published |
| vincentsch/explainroo | 1,584 | None | Not used | No license published |
| win4r/video-director | 581 | None | Not used | No license published |

Also seen in the AI LABS video and not used for the same reason (no license published): alchaincyf/huashu-motion, rossark0/rossark-motion-skill, talsiach/take-one, NiazMorshed2007/reanimate.

## Product demos

The tools built for product demos (openvid, argo, explainroo) are all ruled out above. Until one publishes a usable license, demos are made with a screen recording from the iOS Simulator or an Android emulator, cut with this kit, and given captions and motion cards with HyperFrames.

## If an unlicensed tool matters to you

Open an issue on its repository asking the author to add a license. Many authors mean MIT and never added the file.
