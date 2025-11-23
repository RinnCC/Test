import socket
import threading
import json
import base64
from tkinter import *
from tkinter import ttk, simpledialog
import mysql.connector

class ServerGUI:
    def __init__(self):
        # 初始化数据库连接
        self.db_connection = mysql.connector.connect(
            host="localhost",
            user="root",
            password="Yqy12345",
            database="socketchat"
        )
        self.db_cursor = self.db_connection.cursor()


        self.window = Tk()
        self.window.title("服务器端")

        self.var_target = StringVar(value="all")
        control_frame = Frame(self.window)
        control_frame.pack(fill=X, padx=10, pady=5)
        right_frame = Frame(self.window)
        right_frame.pack(side=RIGHT, padx=10, fill=Y)

        # 界面组件
        self.txt_log = Text(self.window, height=15)
        self.txt_log.pack(padx=10, pady=5, fill=X)

        self.txt_msg = Entry(self.window)
        self.txt_msg.pack(side=LEFT, padx=5, in_=control_frame, fill=X, expand=True)   

        self.btn_send = Button(self.window, text="发送系统消息", command=self.send_system_msg)
        self.btn_send.pack(side=LEFT, in_=control_frame)
        
        self.btn_start = Button(self.window, text="启动服务器", command=self.start_server)
        self.btn_start.pack(side=LEFT, padx=10)

        self.btn_stop = Button(self.window, text="停止服务器", command=self.stop_server)
        self.btn_stop.pack(side=LEFT)

        Label(right_frame, text="发送目标").pack()
        Radiobutton(right_frame, text="所有人", variable=self.var_target, value="all").pack(anchor=W)
        Radiobutton(right_frame, text="指定客户端", variable=self.var_target, value="single").pack(anchor=W)

        self.lst_clients = Listbox(self.window, selectmode=SINGLE, height=5)
        self.lst_clients.pack(in_=right_frame, fill=BOTH, expand=True)

        self.btn_refresh = Button(self.window, text="刷新列表", command=self.update_client_list)
        self.btn_refresh.pack(in_=right_frame)
        
        # 服务器参数
        self.host = '127.0.0.1'
        self.port = 8888
        self.server = None
        self.clients = {}  # {client: nickname}
        self.running = False
        
        self.window.mainloop()

    def log(self, message):
        #显示服务器信息
        self.txt_log.insert(END, message + "\n")
        self.txt_log.see(END)

    def update_client_list(self):
        self.lst_clients.delete(0, END)
        for nickname in self.clients.values():
            self.lst_clients.insert(END, nickname)

    def start_server(self):
        if self.running: return
        
        try:
            self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server.bind((self.host, self.port))
            self.server.listen(5)
            self.running = True
            self.log(f"服务器已启动 {self.host}:{self.port}")
            
            accept_thread = threading.Thread(target=self.accept_clients)
            accept_thread.daemon = True
            accept_thread.start()
        except Exception as e:
            self.log(f"启动失败: {str(e)}")

    def stop_server(self):
        if not self.running: return
        
        self.running = False
        for client in list(self.clients.keys()):
            self.remove_client(client)
        
        try:
            self.server.close()
            self.log("服务器已停止")
        except Exception as e:
            self.log(f"停止错误: {str(e)}")

    def accept_clients(self):
        #持续监听客户端连接请求
        while self.running:
            try:
                client, addr = self.server.accept()
                threading.Thread(target=self.handle_client, args=(client,addr)).start()
            except:
                break

    def handle_client(self, client,addr):
        try:
            # 获取昵称
            header = client.recv(4)
            msg_len = int.from_bytes(header, byteorder='big')
            data = client.recv(msg_len)
            msg = json.loads(data.decode())
            
            if msg['type'] == 'nickname':
                nickname = msg['data']
                self.clients[client] = {'nickname': nickname, 'addr': addr}
                self.log(f"{nickname} 已连接，地址：{addr}")
                self.update_client_list()
                self.broadcast({
                    'type': 'system',
                    'data': f"{nickname} 加入了聊天室"
                }, exclude=client)
                
            while self.running:
                header = client.recv(4)
                if not header: break
                msg_len = int.from_bytes(header, byteorder='big')
                data = client.recv(msg_len)
                msg = json.loads(data.decode())
                self.process_message(client, msg)
                
        except:
            self.remove_client(client)

    def process_message(self, client, msg):
        nickname = self.clients.get(client, "未知用户")
        
        if msg['type'] == 'text':
            content = msg['data']
            # 在服务器日志显示客户端消息
            self.log(f"[{nickname}] 发送文字: {content}")
            self.broadcast({
                'type': 'text',
                'data': content,
                'nickname': nickname
            }, exclude=client)

            # 插入聊天记录到数据库
            self.save_to_database(nickname,"all", 'text', content)
            
        elif msg['type'] == 'image':
            filename = msg.get('filename', '未命名图片')
            # 在服务器日志显示图片信息
            self.log(f"[{nickname}] 发送图片: {filename} ({len(msg['data'])//1024}KB)")
            self.broadcast({
                'type': 'image',
                'data': msg['data'],
                'filename': filename,
                'nickname': nickname
            }, exclude=client)
            #插入图片消息到数据库
            self.save_to_database(nickname,"all", 'image', filename)

    def broadcast(self, message, exclude=None):
        data = json.dumps(message).encode()
        header = len(data).to_bytes(4, byteorder='big')
        
        for client in list(self.clients.keys()):
            if client != exclude:
                try:
                    client.send(header + data)
                except:
                    self.remove_client(client)

    def send_system_msg(self):
        msg = self.txt_msg.get().strip()
        if not msg:
            return
        
        target_type = self.var_target.get()
        full_msg = f"【系统通知】{msg}"
        message = {
            'type': 'system',
            'data': full_msg,
            'is_private': False
        }
        
        try:
            if target_type == "single":
                selected = self.lst_clients.curselection()
                if not selected:
                    self.log("发送失败：请先选择目标客户端")
                    return
                
                nickname = self.lst_clients.get(selected[0])
                client = self.find_client_by_nickname(nickname)
                
                if client:
                    self.log(f"已私信发送给 {nickname}: {full_msg}")
                    message['is_private'] = True
                    self.send_to_client(client, message)
                    # 插入系统消息到数据库
                    self.save_to_database("系统", nickname,"txt", full_msg)
                else:
                    self.log(f"发送失败：{nickname} 已断开连接")
            else:
                self.log(f"已广播系统消息: {full_msg}")
                self.broadcast(message)
                # 插入系统消息到数据库
                self.save_to_database("系统", "all","txt", full_msg)

        except Exception as e:
            self.log(f"发送失败: {str(e)}")
        finally:
            self.txt_msg.delete(0, END)

    def find_client_by_nickname(self, nickname):
        for client, name in self.clients.items():
            if name == nickname:
                return client
        return None

    def send_to_client(self, client, message):
        try:
            data = json.dumps(message).encode()
            header = len(data).to_bytes(4, byteorder='big')
            client.send(header + data)
        except:
            self.remove_client(client)


    def remove_client(self, client):
        if client in self.clients:
            nickname = self.clients[client]
            del self.clients[client]
            self.log(f"{nickname} 已断开连接")
            self.update_client_list()
            self.broadcast({
                'type': 'system',
                'data': f"{nickname} 离开了聊天室"
            })
            try:
                client.close()
            except:
                pass

    def save_to_database(self, nickname, receivername,message_type, message):
        try:
            sql = "INSERT INTO chatlogs (sendname, receivername,message_type, message) VALUES (%s, %s, %s, %s)"
            values = (nickname, receivername,message_type, message)
            self.db_cursor.execute(sql, values)
            self.db_connection.commit()
        except Exception as e:
            self.log(f"数据库插入失败: {str(e)}")

    def __del__(self):
        if hasattr(self, 'db_connection') and self.db_connection.is_connected():
            self.db_cursor.close()
            self.db_connection.close()

if __name__ == "__main__":
    ServerGUI()

    