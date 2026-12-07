# Author Guide

If you are publishing on *LeanPub* this explains how you can create and maintain your books using fp2md. It assumes that you are familair with creating and editing mindmaps using [Freeplane](https://www.freeplane.org/wiki/index.php/Home).

You will need to install Freeplane if you have not done so. If you want to mark up links to video you will also need to copy the contents of the `icons` directory in to your Freeplane user icons using the instructions [here](https://www.freeplane.org/wiki/index.php/User_icons)

## Creating a book

1. Create the outline as a Freeplane mindmap called `contents`.
1. Under it, create a directory named `manuscript` and a sub-directory named `resources`.
1. Create chapters as top-level branches.
    1. Create the branches in the same order that they should appear in the book
    1. The text of the branch should be the title of the chapter.
1. Add topics and sub-topics as branches and sub-branches of their chapters. You can add branches to any depth.
1. Add branches with *links* to add links to local resources, current or planned. These should be filenames without a preceding path. E.G. `author.jpg`, `example.svg` images should have an extension of `jpg`, `jpeg`, `png`, `gif` or `svg`. The text of the branch will be used as the caption for the image.
1. Place local resources in the `resources` directory as you create them.

Run `create.py` from inside the manuscript directory.

It will create Books.txt and files containing the headings and resource links for each chapter.

The name of each chapter will be generated from its first heading, preceded by a three digit number that is a multiple of 10.

## Maintaining a book

If you have added or removed content, you can cross-check the manuscript and resources against the outline map by running `map_diff.py`.

The output will report any differences between the two, and will also highlight any resources that are cited in the text but not present in the resources directory.

Once work has started on the markdown contents you will not normally make changes to the original mindmap. It would be possible to create code to create a map from a manuscript but I have no need for this at present.

Once work on the contents have started there are tools to monitor progress and detect missing or redundant resources.

## Monitoring progress

Once you moved from outlining to writing mode you can use `burndown.py` to measure your progress.