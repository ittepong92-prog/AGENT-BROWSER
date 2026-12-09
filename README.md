การทำงานอัตโนมัติของเบราว์เซอร์สำหรับเอเจนต์ AI: เปิดหน้าเว็บ อ่านเนื้อหาในรูปแบบโครงสร้างการเข้าถึง และดำเนินการกับองค์ประกอบต่างๆ จากโครงสร้างพื้นฐาน

ผลิตภัณฑ์ Vercel Labs เวอร์ชัน npm: agent-browser ใบอนุญาต: Apache-2.0 จำนวนการดาวน์โหลด npm ต่อเดือน: agent-browser skills.sh

agent-browser เป็น CLI ที่สร้างจากภาษา Rust ซึ่งช่วยให้เอเจนต์ AI มีเบราว์เซอร์ที่สามารถควบคุมได้ทีละคำสั่ง โดยsnapshotจะส่งคืนหน้าเว็บในรูปแบบข้อความกระชับพร้อมการอ้างอิง เช่น@e1สำหรับแต่ละองค์ประกอบ เอเจนต์จะดำเนินการกับการอ้างอิง อ่านหน้าเว็บอีกครั้งเพื่อตรวจสอบผลลัพธ์ และทำซ้ำ เบราว์เซอร์จะเปิดอยู่ตลอดระหว่างคำสั่ง ดังนั้นแต่ละขั้นตอนจึงเป็นการเรียกใช้เชลล์สั้นๆ เพียงครั้งเดียว

ติดตั้ง
npm install -g agent-browser
agent-browser install           # download Chrome for Testing (first time only)
โฮมบรูว์: brew install agent-browserจากนั้นagent-browser install.
ลินุกซ์: agent-browser install --with-depsจะติดตั้งไลบรารีระบบของเบราว์เซอร์ด้วยเช่นกัน
ไม่ต้องติดตั้ง: npx agent-browser open example.com .
การติดตั้งโปรเจ็กต์ การสร้างจากซอร์สโค้ดupgradeและdoctorอื่นๆ จะกล่าวถึงในส่วนการติดตั้ง

เริ่มต้นอย่างรวดเร็ว
agent-browser open example.com
agent-browser snapshot -i       # interactive elements, each with a ref
agent-browser click @e1         # act on a ref from that snapshot
agent-browser get url           # check the result
agent-browser close
ภาพถ่ายสำหรับexample.com:

- link "Learn more" [ref=e1]
Refs อธิบายหน้าเว็บ ณ เวลาที่บันทึกภาพหน้าจอ หลังจากเปลี่ยนหน้าหรือมีการเปลี่ยนแปลง DOM ให้บันทึกภาพหน้าจอใหม่ก่อนที่จะใช้ refs อีกครั้ง
ตัวเลือก CSS, ข้อความ, XPath และตัวระบุตำแหน่งเชิงความหมายก็สามารถใช้งานได้เช่นกัน ตัวอย่างเช่นagent-browser find role button click --name "Submit"ดูที่ ตัวเลือก (Selectors )
การคลิกจะล้มเหลว แทนที่จะแสดงว่าสำเร็จ เมื่อเป้าหมายถูกซ่อน ถูกปิดใช้งาน อยู่นอกขอบเขตการมองเห็น หรือถูกบดบังด้วยองค์ประกอบอื่น เช่น แบนเนอร์ขอความยินยอม ให้ปิดองค์ประกอบที่บดบังนั้น ถ่ายภาพหน้าจอใหม่ แล้วลองใหม่อีกครั้ง
คำแนะนำโดยละเอียดทั้งหมดอยู่ในส่วน " เริ่มต้นใช้งานอย่างรวดเร็ว "

วิธีการทำงาน
CLI จะส่งคำสั่งแต่ละคำสั่งไปยังดีมอนที่ทำงานอยู่เบื้องหลัง ซึ่งจะเริ่มต้นทำงานเมื่อได้รับคำสั่งแรกและควบคุมเบราว์เซอร์ผ่านโปรโตคอล Chrome DevTools โดยแต่ละคำสั่ง--sessionจะมีดีมอนและเบราว์เซอร์เป็นของตัวเอง โดยค่าเริ่มต้น ดีมอนจะปิดเบราว์เซอร์แบบเฮดเลสและออกจากระบบหลังจากไม่มีคำสั่งใดๆ เป็นเวลาหนึ่งชั่วโมง โดยจะบันทึกสถานะไว้ก่อนเมื่อมีการกำหนดค่าการคงสถานะเซสชัน ไว้

Chrome สำหรับการทดสอบเป็นเบราว์เซอร์เริ่มต้น คุณยังสามารถเชื่อมต่อกับ Chrome ที่กำลังทำงานอยู่ได้โดยใช้--cdpหรือ--auto-connect( โหมด CDP ) เลือก เอนจิน LightpandaหรือObscuraโดยใช้--engineขับเคลื่อน Mobile Safari ในiOS Simulatorหรือใช้ผู้ให้บริการเบราว์เซอร์บนคลาวด์ เช่นBrowserbase , Browserless , Browser Use , KernelหรือAgentCore

โปรดดูคู่มือเอนจิ้นของ Firefox

สำหรับเอเจนต์ AI
CLI จะจัดส่งทักษะที่ตรงกับเวอร์ชันของมัน:

agent-browser skills get core                 # the core loop, refs, waiting, and common workflows
agent-browser skills get core --ref commands  # one reference, such as the full command list
agent-browser skills get core --full          # adds the full command reference and templates
agent-browser skills list                     # specialized skills: electron, slack, dogfood, and more
ติดตั้งทักษะการค้นหาลงในชุดเครื่องมือตัวแทนจากskills.sh :

npx skills add vercel-labs/agent-browser
สกิลที่ติดตั้งไว้เป็นเพียงโครงร่างเล็กๆ ที่บอกให้เอเจนต์โหลดagent-browser skills get coreดังนั้นคำสั่งของมันจึงตรงกับ CLI ที่ติดตั้งไว้เสมอ หรือเพิ่มสิ่งนี้ลงในไฟล์ของคุณAGENTS.md:

Use `agent-browser` for browser automation. Before the first use, run
`agent-browser skills get core` and follow it.
สำหรับไคลเอ็นต์ MCP agent-browser mcpจะเริ่มต้นเซิร์ฟเวอร์ MCP ผ่านทาง stdio ดูรายละเอียดเพิ่มเติมได้ ที่ เซิร์ฟเวอร์MCP

คำสั่ง
เรียกใช้agent-browser --helpเพื่อดูรายการทั้งหมด หรือ เรียก agent-browser <command> --helpใช้สำหรับคำสั่งเดียว

กลุ่ม	คำสั่ง	เอกสาร
นำทางและอ่าน	open, back, forward, reload, read, snapshot, get,is	แกนหลัก , ภาพรวม
โต้ตอบ	click, dblclick, fill, type, press, keyboard, hover, focus, select, check, uncheck, scroll, drag, upload, mouse,find	แกนหลัก , ค้นหาองค์ประกอบ
รอสักครู่	wait	รอสักครู่
จับภาพ	screenshot, pdf, record, download,diff	การบันทึก , การเปรียบเทียบความแตกต่าง , ไฟล์
สถานะของเพจและเครือข่าย	cookies, storage, network, set, clipboard, eval,pushstate	เครือข่าย , การตั้งค่า
แท็บ เฟรม และกล่องโต้ตอบ	tab, frame,dialog	แท็บและเฟรม
การดีบักและประสิทธิภาพ	console, errors, highlight, inspect, trace, profiler, vitals, react,a11y	การดีบัก , โปรไฟล์เลอร์ , React
เซสชันและการตรวจสอบสิทธิ์	session, state, auth, profiles, confirm,deny	เซสชัน , ความปลอดภัย
เอเจนต์และการผสานรวม	skills, mcp, webmcp, flow, chat, batch,plugin	ทักษะ , WebMCP , ปลั๊กอิน
สังเกต	stream,dashboard	การสตรีมมิ่ง , แดชบอร์ด
การตั้งค่า	install, upgrade, doctor, connect,close	การติดตั้ง
แฟล็ก ตัวแปรสภาพแวดล้อม และอื่นๆagent-browser.jsonมีเอกสารอธิบายไว้ในส่วนการกำหนดค่า

แพลตฟอร์ม
ไฟล์ไบนารีแบบเนทีฟมีให้สำหรับ macOS (ARM64, x64), Linux (ARM64, x64, glibc และ musl) และ Windows (x64) แพ็กเกจ npm จะเลือกไฟล์ไบนารีที่เหมาะสมสำหรับระบบปฏิบัติการนั้นๆ

การพัฒนา
การสร้างจากซอร์สโค้ดต้องใช้ Node.js เวอร์ชัน 24 หรือใหม่กว่า, pnpm เวอร์ชัน 11 หรือใหม่กว่า และ Rust:

pnpm install
pnpm build:source               # builds the dashboard and the native CLI
pnpm link --global
agent-browser install
เรียกใช้การตรวจสอบ Rust จากcli/:

cargo fmt -- --check
cargo clippy
cargo test
cargo test e2e -- --ignored --test-threads=1   # launches real headless Chrome
ไฟล์ AGENTS.mdแสดงรายการไฟล์ที่ต้องอัปเดตทุกครั้งที่มีการเปลี่ยนแปลง การตรวจสอบเอกสาร และกระบวนการเผยแพร่

เอกสารประกอบ
agent-browser.dev : บทนำ คู่มือ และข้อมูลอ้างอิง
คำสั่งและการกำหนดค่า
ระบบรักษาความปลอดภัย : ระบบจัดเก็บข้อมูลการตรวจสอบสิทธิ์, รายชื่อโดเมนที่อนุญาต, นโยบายการดำเนินการ และขอบเขตเนื้อหา
Next.js, Vercelและeve : การเรียกใช้ agent-browser ใน Vercel Sandbox และเอเจนต์ eve
บันทึกการเปลี่ยนแปลง
ใบอนุญาต
Apache-2.0
