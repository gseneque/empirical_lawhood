-- SPDX-License-Identifier: MPL-2.0
-- Use Pandoc's figure/table captions and stable labels throughout the edition.
local latex = FORMAT == 'latex'

local function caption_list(doc)
  local blocks = pandoc.Blocks({pandoc.Header(1, 'Figure captions')})
  local number = 0
  doc:walk({Figure = function(figure)
    number = number + 1
    local caption = figure.caption.long[1].content:clone()
    caption:insert(1, pandoc.Space())
    caption:insert(1, pandoc.Strong('Figure ' .. number .. '.'))
    blocks:insert(pandoc.Para(caption))
  end})
  return pandoc.Pandoc(blocks)
end

local function add_table_note(tbl, note)
  local text = note.content[1].content
  text:insert(1, pandoc.Space())
  text:insert(1, pandoc.Emph('Note.'))
  if latex then
    -- A spanning longtable cell needs an explicit measure to wrap the note.
    text:insert(1, pandoc.RawInline('latex',
      '\\parbox[t]{\\dimexpr\\linewidth-2\\tabcolsep\\relax}{\\raggedright\\footnotesize '))
    text:insert(pandoc.RawInline('latex', '}'))
  end
  local cell = pandoc.Cell(pandoc.Plain(text), 'AlignLeft', 1, #tbl.colspecs)
  tbl.foot.rows:insert(pandoc.Row({cell}))
end

local function format_blocks(blocks)
  local result = pandoc.Blocks({})
  for _, block in ipairs(blocks) do
    if block.t == 'Div' and block.classes:includes('table-note') then
      local tbl = result[#result]
      assert(tbl and tbl.t == 'Table' and #block.content == 1,
        'A table note must follow its table and contain one paragraph.')
      add_table_note(tbl, block)
      if latex then
        -- Reserve room for these short results tables and their denominator notes.
        result:insert(#result, pandoc.RawBlock('latex', '\\Needspace{12\\baselineskip}'))
      end
    else
      result:insert(block)
    end
  end
  return result
end

local function number_equation(div)
  if latex and div.identifier:match('^eq:[%w-]+$') then
    local math = div.content[1].content[1]
    assert(math.t == 'Math' and math.mathtype == 'DisplayMath',
      'An equation label must enclose display math: ' .. div.identifier)
    local expression = math.text:match('^%s*(.-)%s*$')
    return pandoc.RawBlock('latex',
      '\\begin{equation}\\label{' .. div.identifier .. '}\n' .. expression .. '\n\\end{equation}')
  end
end

local function display_reference(link, numbers)
  local kind, id = link.target:match('^#(%a+):([%w-]+)$')
  if kind ~= 'eq' and kind ~= 'fig' and kind ~= 'tbl' then return end
  local label = kind .. ':' .. id
  local ref = latex and ('\\ref*{' .. label .. '}') or tostring(assert(numbers[label], label))
  if kind == 'eq' then ref = '(' .. ref .. ')' end
  link.content:insert(latex and pandoc.RawInline('latex', '~' .. ref) or pandoc.Str(' ' .. ref))
  return link
end

-- Word and HTML retain native objects and links. Their writers need explicit
-- display numbers; LaTeX assigns its own counters when typesetting captions.
local function number_displays(doc, numbers)
  local counts = {fig = 0, tbl = 0, eq = 0}
  local function mark(block)
    local kind = block.identifier:match('^(%a+):')
    if not counts[kind] then return end
    counts[kind] = counts[kind] + 1
    local n = counts[kind]
    numbers[block.identifier] = n
    if kind == 'eq' then
      block.content[1].content:insert(pandoc.Span(' (' .. n .. ')', {class = 'equation-number'}))
    else
      local caption = block.caption.long[1].content
      caption:insert(1, pandoc.Space())
      caption:insert(1, pandoc.Strong((kind == 'fig' and 'Figure ' or 'Table ') .. n .. '.'))
    end
    return block
  end
  return doc:walk({Figure = mark, Table = mark, Div = mark})
end

local function publication_details(meta)
  local function value(name)
    return meta[name] and pandoc.utils.stringify(meta[name]) or ''
  end
  local doi = value('version-doi')
  if meta['publication-title-block'] then
    local orcid, email = value('author-orcid'), value('correspondence-email')
    local details = pandoc.Inlines({pandoc.Link('ORCID ' .. orcid, 'https://orcid.org/' .. orcid)})
    if email ~= '' then
      details:extend(pandoc.Inlines(' · Correspondence: '))
      details:insert(pandoc.Link(email, 'mailto:' .. email))
    end
    details:insert(pandoc.LineBreak())
    details:extend(pandoc.Inlines('Preprint · Version ' .. value('edition-version')))
    if value('release-date') ~= '' then
      details:extend(pandoc.Inlines(' · ' .. value('release-date')))
    elseif doi == '' then
      details:extend(pandoc.Inlines(' (in preparation)'))
    end
    if doi ~= '' then
      details:insert(pandoc.LineBreak())
      details:insert(pandoc.Link('DOI ' .. doi, 'https://doi.org/' .. doi))
    end
    meta.date = pandoc.MetaInlines(details)
  end
  return doi:match('^10%.5281/zenodo%.(%d+)$')
end

-- The four PDFs are siblings when downloaded. An assigned version DOI also
-- provides a direct address for each file in the hosted Zenodo record.
local function companion_link(link, record)
  local file, fragment = link.target:match('^([%w/_.-]+%.pdf)#(.+)$')
  if not file then return end
  local page = fragment:match('^page=(%d+)$')
  local destination = fragment:match('^nameddest=([%w-]+)$')
  if not (page or destination) then return end
  local content = pandoc.Inlines({})
  if latex then
    local href = page and ('\\href[page=' .. page .. ']{' .. file .. '}{')
      or ('\\href{' .. file .. '\\#' .. destination .. '}{')
    content:insert(pandoc.RawInline('latex', href))
    content:extend(link.content)
    content:insert(pandoc.RawInline('latex', '}'))
  else
    content:insert(link)
  end
  if record and (destination or link.classes:includes('online-copy')) then
    content:insert(pandoc.Space())
    content:insert(pandoc.Link('(online)', 'https://zenodo.org/records/' .. record .. '/files/' .. link.target))
  end
  return content
end

-- Keep the abstract copyable as the same plain text used in the deposit.
-- Empty TeX groups prevent ff, fi and fl from becoming single PDF glyphs.
local function separate_ligatures(word)
  if not word.text:find('f[fil]') then return end
  local parts, start = pandoc.Inlines({}), 1
  while true do
    local pos = word.text:find('f[fil]', start)
    if not pos then break end
    parts:insert(pandoc.Str(word.text:sub(start, pos)))
    parts:insert(pandoc.RawInline('latex', '{}'))
    start = pos + 1
  end
  parts:insert(pandoc.Str(word.text:sub(start)))
  return parts
end

local function layout(doc)
  if doc.meta['figure-captions-only'] then return caption_list(doc) end
  if not doc.meta.title and doc.blocks[1] and doc.blocks[1].t == 'Header'
      and doc.blocks[1].level == 1 then
    doc.meta.title = pandoc.MetaInlines(doc.blocks:remove(1).content)
  end
  local record = publication_details(doc.meta)
  local numbers = {}
  if not latex then doc = number_displays(doc, numbers) end
  doc = doc:walk({Blocks = format_blocks, Div = number_equation,
                  Link = function(link)
                    return display_reference(link, numbers) or companion_link(link, record)
                  end})
  if latex then
    local blocks = pandoc.Blocks({})
    local in_abstract = false
    for _, block in ipairs(doc.blocks) do
      if block.t == 'Header' then
        in_abstract = block.identifier == 'abstract'
        -- Internal section links use LaTeX counters. Give sibling PDFs a
        -- literal destination at the heading that survives repagination.
        if block.identifier:match('^study%-%d+$') or block.identifier:match('^note%-%d+$') then
          block.content:insert(1, pandoc.RawInline('latex',
            '\\texorpdfstring{\\protect\\raisebox{\\baselineskip}[0pt][0pt]{\\protect\\hypertarget{'
              .. block.identifier .. '}{}}}{}'))
        end
        if block.classes:includes('guide-page') then
          blocks:insert(pandoc.RawBlock('latex', '\\clearpage'))
        elseif doc.meta.bibliography and block.level <= 2 then
          blocks:insert(pandoc.RawBlock('latex', '\\FloatBarrier'))
          if block.identifier == 'references' then
            -- Start the bibliography on its own page with a two-digit label column.
            blocks:insert(pandoc.RawBlock('latex',
              '\\clearpage\\fontsize{9.5}{11.1}\\selectfont\\setlength{\\csllabelwidth}{2em}'))
          end
        end
      end
      if in_abstract and block.t == 'Para' then
        block = block:walk({Str = separate_ligatures})
      end
      blocks:insert(block)
    end
    doc.blocks = blocks
  end
  return doc
end

local function print_figure(figure)
  if latex then
    figure.attributes['latex-placement'] = 'htbp'
    return figure
  end
end

local function print_image(image)
  if latex and image.src:match('^figures/[^/]+%.svg$') then
    image.src = image.src:gsub('%.svg$', '.pdf')
    return image
  end
end

local function print_code(code)
  if not latex then return end
  -- Keep digests and revision IDs on one line. Separate adjacent f glyphs
  -- so that PDF readers copy the original ASCII even in fonts with ligatures.
  if #code.text >= 8 and code.text:match('^%x+$') then
    local hex = code.text:gsub('f', 'f{}')
    return pandoc.RawInline('latex', '\\mbox{\\texttt{' .. hex .. '}}')
  end
  if #code.text > 32 and code.text:match('^[%w/_.-]+$') then
    return pandoc.RawInline('latex', '{\\urlstyle{tt}\\nolinkurl{' .. code.text .. '}}')
  end
end

return {{Image = print_image, Figure = print_figure, Code = print_code,
         Pandoc = layout}}
