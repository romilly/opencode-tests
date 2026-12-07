<map version="freeplane 1.5.9">
<!--To view this file, download free mind mapping software Freeplane from http://freeplane.sourceforge.net -->
<node TEXT="My Book" FOLDED="false" ID="ID_1723255651" CREATED="1283093380553" MODIFIED="1566666086947"><hook NAME="MapStyle">
    <properties fit_to_viewport="false;" show_note_icons="true"/>

<map_styles>
<stylenode LOCALIZED_TEXT="styles.root_node" STYLE="oval" UNIFORM_SHAPE="true" VGAP_QUANTITY="24.0 pt">
<font SIZE="24"/>
<stylenode LOCALIZED_TEXT="styles.predefined" POSITION="right" STYLE="bubble">
<stylenode LOCALIZED_TEXT="default" MAX_WIDTH="600.0 px" COLOR="#000000" STYLE="as_parent">
<font NAME="SansSerif" SIZE="10" BOLD="false" ITALIC="false"/>
</stylenode>
<stylenode LOCALIZED_TEXT="defaultstyle.details"/>
<stylenode LOCALIZED_TEXT="defaultstyle.attributes">
<font SIZE="9"/>
</stylenode>
<stylenode LOCALIZED_TEXT="defaultstyle.note"/>
<stylenode LOCALIZED_TEXT="defaultstyle.floating">
<edge STYLE="hide_edge"/>
<cloud COLOR="#f0f0f0" SHAPE="ROUND_RECT"/>
</stylenode>
</stylenode>
<stylenode LOCALIZED_TEXT="styles.user-defined" POSITION="right" STYLE="bubble">
<stylenode LOCALIZED_TEXT="styles.topic" COLOR="#18898b" STYLE="fork">
<font NAME="Liberation Sans" SIZE="10" BOLD="true"/>
</stylenode>
<stylenode LOCALIZED_TEXT="styles.subtopic" COLOR="#cc3300" STYLE="fork">
<font NAME="Liberation Sans" SIZE="10" BOLD="true"/>
</stylenode>
<stylenode LOCALIZED_TEXT="styles.subsubtopic" COLOR="#669900">
<font NAME="Liberation Sans" SIZE="10" BOLD="true"/>
</stylenode>
<stylenode LOCALIZED_TEXT="styles.important">
<icon BUILTIN="yes"/>
</stylenode>
</stylenode>
<stylenode LOCALIZED_TEXT="styles.AutomaticLayout" POSITION="right" STYLE="bubble">
<stylenode LOCALIZED_TEXT="AutomaticLayout.level.root" COLOR="#000000">
<font SIZE="18"/>
</stylenode>
<stylenode LOCALIZED_TEXT="AutomaticLayout.level,1" COLOR="#0033ff">
<font SIZE="16"/>
</stylenode>
<stylenode LOCALIZED_TEXT="AutomaticLayout.level,2" COLOR="#00b439">
<font SIZE="14"/>
</stylenode>
<stylenode LOCALIZED_TEXT="AutomaticLayout.level,3" COLOR="#990000">
<font SIZE="12"/>
</stylenode>
<stylenode LOCALIZED_TEXT="AutomaticLayout.level,4" COLOR="#111111">
<font SIZE="10"/>
</stylenode>
</stylenode>
</stylenode>
</map_styles>
</hook>
<hook NAME="AutomaticEdgeColor" COUNTER="4" RULE="ON_BRANCH_CREATION"/>
<node TEXT="Introduction" POSITION="right" ID="ID_504941385" CREATED="1566666105643" MODIFIED="1585309736090">
<icon BUILTIN="gohome"/>
<icon BUILTIN="button_ok"/>
<edge COLOR="#808080"/>
<richcontent TYPE="NOTE">

<html>
  <head>
    
  </head>
  <body>
    <p>
      This is a test book.
    </p>
  </body>
</html>
</richcontent>
</node>
<node TEXT="Chapter One" POSITION="right" ID="ID_1251245708" CREATED="1566666087849" MODIFIED="1566666165561">
<icon BUILTIN="pencil"/>
<edge COLOR="#808080"/>
<richcontent TYPE="NOTE">

<html>
  <head>
    
  </head>
  <body>
    <p>
      Text for chapter one
    </p>
  </body>
</html>
</richcontent>
<node TEXT="surprise" ID="ID_142531713" CREATED="1566744811076" MODIFIED="1566745061384" LINK="images/road_sign.png"/>
<node TEXT="don&apos;t include my title" ID="ID_354529635" CREATED="1584525637908" MODIFIED="1585311565560" LINK="../../../authoring.md">
<icon BUILTIN="image"/>
</node>
<node TEXT="" ID="ID_1472867530" CREATED="1584544407127" MODIFIED="1585309764968" LINK="../../../convert.py"/>
</node>
<node TEXT="Chapter Two" POSITION="right" ID="ID_1984726842" CREATED="1566666094999" MODIFIED="1566666178479">
<edge COLOR="#808080"/>
<richcontent TYPE="NOTE">

<html>
  <head>
    
  </head>
  <body>
    <p>
      Text for Chapter Two
    </p>
  </body>
</html>
</richcontent>
<node TEXT="topic A" ID="ID_1535141989" CREATED="1583673826924" MODIFIED="1583673855635"><richcontent TYPE="NOTE">

<html>
  <head>
    
  </head>
  <body>
    <p>
      This topic should be included
    </p>
  </body>
</html>
</richcontent>
</node>
<node TEXT="topic B" ID="ID_1367553901" CREATED="1583673856602" MODIFIED="1585309476216">
<icon BUILTIN="broken-line"/>
<richcontent TYPE="NOTE">

<html>
  <head>
    
  </head>
  <body>
    <p>
      This topic is much more interesting.
    </p>
  </body>
</html>
</richcontent>
</node>
</node>
<node TEXT="Ignored" POSITION="right" ID="ID_1752046508" CREATED="1585309785154" MODIFIED="1585310420777">
<icon BUILTIN="button_cancel"/>
<icon BUILTIN="clapper"/>
<edge COLOR="#808080"/>
</node>
</node>
</map>
