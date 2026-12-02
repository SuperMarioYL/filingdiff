# Record the real CLI against the shipped synthetic fixture.
# Render with: vhs assets/demo.tape
Output assets/demo.gif

Set Shell "bash"
Set FontSize 18
Set Width 1200
Set Height 700

Type "filingdiff brief eval/fixtures/annual-report.pdf" Enter
Sleep 12s
Type "sed -n '1,30p' brief.md" Enter
Sleep 10s
Type "filingdiff eval" Enter
Sleep 10s
