-- Rime Lua extensions for wugniu_soutseu (吴语·苏州)
-- 1. placename_hint_filter: 当用户输入特殊地名的“字面读音”时，在候选词旁自动备注“实际苏州话读音”
--    (例如打 loq mou 出「陆墓」时，旁注 〔实读 loq m〕)

local PLACENAME_ACTUAL = {
   ["北浩街"] = "poq ngau ka",
   ["碧凤坊"] = "piq ghon faon",
   ["碧鳳坊"] = "piq ghon faon",
   ["马大箓巷"] = "mo daeq deu ghaon",
   ["馬大籙巷"] = "mo daeq deu ghaon",
   ["马医科"] = "mo gni khou",
   ["馬醫科"] = "mo gni khou",
   ["葑门"] = "fu men",
   ["葑門"] = "fu men",
   ["带城桥"] = "te zen jiau",
   ["帶城橋"] = "te zen jiau",
   ["天津"] = "thie tshin",
   ["铁瓶巷"] = "thiq bi ghaon",
   ["鐵瓶巷"] = "thiq bi ghaon",
   ["大柳枝巷"] = "dou lieu tsen ghaon",
   ["小柳枝巷"] = "siau lieu tsen ghaon",
   ["调丰巷"] = "diau fen ghaon",
   ["調豐巷"] = "diau fen ghaon",
   ["南浩街"] = "noe ngau ka",
   ["芦墟"] = "lou chiu",
   ["蘆墟"] = "lou chiu",
   ["临顿路"] = "len ten lou",
   ["臨頓路"] = "len ten lou",
   ["角直"] = "loq zeq",
   ["甪直"] = "loq zeq",
   ["陆墓"] = "loq m",
   ["陸墓"] = "loq m",
   ["装驾桥巷"] = "tsaon ka jiau ghaon",
   ["裝駕橋巷"] = "tsaon ka jiau ghaon",
   ["枣市桥"] = "tsau tsy jiau",
   ["棗市橋"] = "tsau tsy jiau",
   ["震泽"] = "tsin zaeq",
   ["震澤"] = "tsin zaeq",
   ["接驾桥"] = "tsiq ka jiau",
   ["接駕橋"] = "tsiq ka jiau",
   ["胥口"] = "syu kheu",
   ["乘马坡巷"] = "zen mo bi ghaon",
   ["乘馬坡巷"] = "zen mo bi ghaon",
   ["谢衙前"] = "zian nga zie",
   ["謝衙前"] = "zian nga zie",
   ["盛泽"] = "zan zaeq",
   ["盛澤"] = "zan zaeq",
   ["盛家带"] = "zan ka de",
   ["盛家帶"] = "zan ka de",
   ["上津桥"] = "zaon sin jiau",
   ["上津橋"] = "zaon sin jiau",
   ["陈墓"] = "zen m",
   ["陳墓"] = "zen m",
   ["硕放"] = "zaeq faon",
   ["碩放"] = "zaeq faon",
   ["日晖桥"] = "zaeq hue jiau",
   ["日暉橋"] = "zaeq hue jiau",
   ["乔司空巷"] = "jiau sy kou ghaon",
   ["喬司空巷"] = "jiau sy kou ghaon",
   ["油斯弄"] = "gnieu sy lon",
   ["浒墅关"] = "shiu zy kue",
   ["滸墅關"] = "shiu zy kue",
   ["唯亭"] = "yi din",
   ["游马坡巷"] = "yeu meq pou ghaon",
   ["游馬坡巷"] = "yeu meq pou ghaon",
   ["阳澄湖"] = "yan zan wou",
   ["陽澄湖"] = "yan zan wou",
   ["养育巷"] = "yan gnioq ghaon",
   ["養育巷"] = "yan gnioq ghaon",
   ["钮家巷"] = "ngeu ka ghaon",
   ["鈕家巷"] = "ngeu ka ghaon",
   ["梵门桥巷"] = "nge men jiau ghaon",
   ["梵門橋巷"] = "nge men jiau ghaon",
   ["乐桥"] = "ngoq jiau",
   ["樂橋"] = "ngoq jiau",
   ["下津桥"] = "gho sin jiau",
   ["下津橋"] = "gho sin jiau",
   ["皇废基"] = "waon fu ci",
   ["皇廢基"] = "waon fu ci",
   ["黄埭"] = "waon de",
   ["黃埭"] = "waon de",
   ["黄鹂坊桥"] = "waon gni faon jiau",
   ["黃鸝坊橋"] = "waon gni faon jiau",
   ["因果巷"] = "an kou ghaon",
   ["吴趋坊"] = "ng tshyu faon",
   ["吳趨坊"] = "ng tshyu faon",
}

-- 字面音特征对照：用于判断是否输入了字面音（若非实际音则加注 〔实读 ...〕）
local function normalize_py(s)
   return (s or ""):gsub("[%s']", ""):lower()
end

function placename_hint_filter(input, env)
   local raw_in = normalize_py(env.engine.context.input)
   local exact_buf = {}
   local derived_buf = {}
   local count = 0
   local MAX_BUF = 40

   local function annotate_placename(cand)
      local actual = PLACENAME_ACTUAL[cand.text]
      if actual then
         local actual_compact = normalize_py(actual)
         -- 判断用户输入是否为该地名的实际读音（完整、前缀或无空格连续输入）
         local is_actual = false
         if raw_in ~= "" then
            if actual_compact:sub(1, #raw_in) == raw_in or raw_in:sub(1, #actual_compact) == actual_compact then
               is_actual = true
            end
         end
         if not is_actual then
            local genuine = cand:get_genuine()
            local cur_cmt = genuine.comment or ""
            if not cur_cmt:find("实读", 1, true) then
               if cur_cmt == "" then
                  genuine.comment = "〔实读 " .. actual .. "〕"
               else
                  genuine.comment = cur_cmt .. " 〔实读 " .. actual .. "〕"
               end
            end
         end
      end
   end

   for cand in input:iter() do
      local pre_cmt = cand:get_genuine().comment or ""
      annotate_placename(cand)
      if count < MAX_BUF then
         count = count + 1
         if pre_cmt == "" then
            table.insert(exact_buf, cand)
         else
            table.insert(derived_buf, cand)
         end
      else
         if exact_buf then
            for _, c in ipairs(exact_buf) do yield(c) end
            for _, c in ipairs(derived_buf) do yield(c) end
            exact_buf = nil
            derived_buf = nil
         end
         yield(cand)
      end
   end

   if exact_buf then
      for _, c in ipairs(exact_buf) do yield(c) end
      for _, c in ipairs(derived_buf) do yield(c) end
   end
end
