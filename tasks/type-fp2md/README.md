fp2md
=====

Freeplane to pdf Converter in Python.

`fp2md` converts a [Freeplane](https://www.freeplane.org/wiki/index.php/Home) mind map to markdown, and then uses `pandoc` to generate pdfs.

The script expects to be called with the path to the mind map as its first argument.
It will create and populate manuscript and resource directories in the same directory as the mind map,
and will create Book.txt, Sample.txt and a chapter for each top-level branch of the mind map.

1. Use a mind map to organise content
    1. Create a branch for each Chapter, Topic, Sub-topic
        1. Chapters include FrontMatter and Appendices
        1. Title, attribute for target wc.
    1. Topic or Sub-topic  branch may contain a link to images (png, svg etc.), code (.sh, .py), videos (.mp4)
        1. Its text will be ignored, but its notes will precede it.
        1. If it's a link to an image it may have width and height attributes.
    1. A chapter may have annotations indicated by Icons:
        1. First Chapter may have a Home Icon which marks it as frontmatter. 
        1. Normal content (no icon)







