hl.monitor({output="",mode="1280x720",position="auto",scale=1})
hl.on("hyprland.start", function() hl.exec_cmd("bash /qa/probe") end)
