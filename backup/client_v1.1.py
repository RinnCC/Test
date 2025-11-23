import socket
import threading
import json
import base64
import os
from datetime import datetime
from tkinter import *
from tkinter import ttk, filedialog
from PIL import Image, ImageTk
from io import BytesIO

class ClientGUI:
    def __init__(self):
        self.window = Tk()
        self.window.title("客户端")
        
        # 连接设置区域
        conn_frame = Frame(self.window)
        conn_frame.pack(padx=10, pady=5, fill=X)
        
        Label(conn_frame, text="服务器IP:").pack(side=LEFT)
        self.txt_ip = Entry(conn_frame, width=15)
        self.txt_ip.insert(0, '127.0.0.1')
        self.txt_ip.pack(side=LEFT, padx=5)
        
        Label(conn_frame, text="端口:").pack(side=LEFT)
        self.txt_port = Entry(conn_frame, width=8)
        self.txt_port.insert(0, '8888')
        self.txt_port.pack(side=LEFT, padx=5)
        
        Label(conn_frame, text="昵称:").pack(side=LEFT)
        self.txt_nickname = Entry(conn_frame, width=15)
        self.txt_nickname.pack(side=LEFT, padx=5)
        
        self.btn_connect = Button(conn_frame, text="连接", command=self.connect_server)
        self.btn_connect.pack(side=LEFT)
        
        # 聊天显示区域
        self.txt_chat = Text(self.window, height=15)
        self.txt_chat.pack(padx=10, pady=5, fill=BOTH, expand=True)
        
        # 消息发送区域
        send_frame = Frame(self.window)
        send_frame.pack(padx=10, pady=5, fill=X)
        
        self.txt_input = Entry(send_frame)
        self.txt_input.pack(side=LEFT, fill=X, expand=True)
        
        self.btn_send = Button(send_frame, text="发送", command=self.send_text, state=DISABLED)
        self.btn_send.pack(side=LEFT, padx=5)
        
        self.btn_image = Button(send_frame, text="图片", command=self.send_image, state=DISABLED)
        self.btn_image.pack(side=LEFT)
        
        self.btn_disconnect = Button(send_frame, text="断开", command=self.disconnect, state=DISABLED)
        self.btn_disconnect.pack(side=LEFT, padx=5)
        
        # 状态栏
        self.lbl_status = Label(self.window, text="未连接", fg="red")
        self.lbl_status.pack(pady=5)
        
        # 网络参数
        self.client = None
        self.connected = False
        self.download_dir = "./downloads/"
        os.makedirs(self.download_dir, exist_ok=True)
        
        self.window.mainloop()

    def log(self, message, prefix="[接收]"):
        self.txt_chat.insert(END, f"{prefix} {message}\n")
        self.txt_chat.see(END)

    def connect_server(self):
        if self.connected: return
        
        nickname = self.txt_nickname.get().strip()
        if not nickname:
            self.lbl_status.config(text="必须输入昵称", fg="red")
            return
            
        try:
            self.client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.client.connect((self.txt_ip.get(), int(self.txt_port.get())))
            self.connected = True
            
            # 发送昵称
            self.send_message({
                'type': 'nickname',
                'data': nickname
            })
            
            # 更新界面状态
            self.lbl_status.config(text="已连接", fg="green")
            self.btn_connect.config(state=DISABLED)
            self.btn_send.config(state=NORMAL)
            self.btn_image.config(state=NORMAL)
            self.btn_disconnect.config(state=NORMAL)
            self.txt_ip.config(state=DISABLED)
            self.txt_port.config(state=DISABLED)
            self.txt_nickname.config(state=DISABLED)
            
            # 启动接收线程
            receive_thread = threading.Thread(target=self.receive_messages)
            receive_thread.daemon = True
            receive_thread.start()
            
        except Exception as e:
            self.lbl_status.config(text=f"连接失败: {str(e)}", fg="red")
            self.connected = False

    def disconnect(self):
        if self.connected:
            try:
                self.connected = False
                self.client.close()
                self.log("连接已断开", "[系统]")
            except: pass
            
        # 重置界面状态
        self.lbl_status.config(text="未连接", fg="red")
        self.btn_connect.config(state=NORMAL)
        self.btn_send.config(state=DISABLED)
        self.btn_image.config(state=DISABLED)
        self.btn_disconnect.config(state=DISABLED)
        self.txt_ip.config(state=NORMAL)
        self.txt_port.config(state=NORMAL)
        self.txt_nickname.config(state=NORMAL)

    def send_text(self):
        text = self.txt_input.get().strip()
        if not text: return
        
        try:
            self.log(text, "[发送]")
            self.send_message({
                'type': 'text',
                'data': text
            })
            self.txt_input.delete(0, END)
        except Exception as e:
            self.log(f"发送失败: {str(e)}", "[错误]")
            self.disconnect()

    def send_image(self):
        path = filedialog.askopenfilename(filetypes=[("图片文件", "*.jpg;*.png;*.gif")])
        if not path: return
        
        try:
            with open(path, "rb") as f:
                img_data = base64.b64encode(f.read()).decode()
            
            self.send_message({
                'type': 'image',
                'data': img_data,
                'filename': os.path.basename(path)
            })
            self.log(f"已发送图片: {os.path.basename(path)}", "[发送]")
        except Exception as e:
            self.log(f"图片发送失败: {str(e)}", "[错误]")
            self.disconnect()

    def send_message(self, message):
        if not self.connected: return
        
        try:
            data = json.dumps(message).encode()
            header = len(data).to_bytes(4, byteorder='big')
            self.client.send(header + data)
        except Exception as e:
            self.log(f"发送失败: {str(e)}", "[错误]")
            self.disconnect()

    def receive_messages(self):
        while self.connected:
            try:
                header = self.client.recv(4)
                if not header: break
                msg_len = int.from_bytes(header, byteorder='big')
                
                data = b''
                while len(data) < msg_len:
                    packet = self.client.recv(msg_len - len(data))
                    if not packet: break
                    data += packet
                
                msg = json.loads(data.decode())
                self.process_message(msg)
                
            except Exception as e:
                if self.connected:
                    self.log(f"连接错误: {str(e)}", "[错误]")
                break

    def process_message(self, msg):
        if msg['type'] == 'text':
            self.log(f"[{msg.get('nickname', '未知用户')}] {msg['data']}")
        elif msg['type'] == 'image':
            self.save_image(msg)
            self.log(f"[{msg.get('nickname', '未知用户')}] 发送了图片: {msg['filename']}")
        elif msg['type'] == 'system':
            self.log(msg['data'], "[系统]")
        # 添加消息间隔线
        self.txt_chat.insert(END, "-"*50 + "\n")
        self.txt_chat.see(END)

    def save_image(self, msg):
        try:
            filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{msg['filename']}"
            save_path = os.path.join(self.download_dir, filename)
            
            img_data = base64.b64decode(msg['data'])
            with open(save_path, "wb") as f:
                f.write(img_data)
            
            #self.log(f"图片已保存至: {save_path}", "[系统]")
        except Exception as e:
            self.log(f"保存失败: {str(e)}", "[错误]")

if __name__ == "__main__":
    ClientGUI()