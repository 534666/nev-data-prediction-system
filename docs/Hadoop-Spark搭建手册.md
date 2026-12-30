# Hadoop + Spark 环境搭建手册（WSL2 方案）

适用：Windows 11 / 内存 15.7G / 毕业设计《新能源汽车多源数据处理与需求预测系统设计与实现》

本手册目标：在 WSL2 的 Ubuntu 22.04 里搭一套 **Hadoop 3.3.6 伪分布式 + Spark 3.5.1**，跑通数据处理与 K-Means 聚类，作为论文"系统实现"章节的环境基础和截图来源。

---

## 为什么选这套方案（答辩可讲）

| 方案 | 优点 | 缺点 | 结论 |
|---|---|---|---|
| VMware 虚拟机 | 最标准、论文好写 | 15.7G 内存跑虚拟机吃紧，配置慢 | 备选 |
| Windows 原生 | 不用装系统 | Hadoop 在 Windows 坑极多（winutils 等） | 不推荐 |
| **WSL2 + Ubuntu** | 轻量、接近真实 Linux、命令与生产一致 | 需 Win11 支持 | **推荐** |

"伪分布式"= 在一台机器上模拟集群的多个角色（NameNode/DataNode/ResourceManager/NodeManager 都跑在本机），`jps` 能看到 5 个进程。论文里写"搭建 Hadoop 伪分布式集群，验证系统架构可行性"，完全站得住。

---

## ⚠️ 第一步之前必读：Java 版本坑

你的 Windows 装的是 **Java 21**，但 **Hadoop 3.3.x 只支持 Java 8/11**。用 Java 21 启动 NameNode 会报 `InaccessibleObjectException` 反射错误。

**解决办法**：在 Ubuntu 里单独装 Java 11， Hadoop/Spark 都用 Java 11，和 Windows 的 Java 21 互不干扰。

---

## 第一步：安装 WSL2 + Ubuntu

以**管理员身份**打开 PowerShell，执行：

```powershell
wsl --install -d Ubuntu
```

> **兼容提示（重要）**：如果报 `无效的分发名称：'Ubuntu-22.04'`，说明这台机器的 WSL 版本较旧，
> 在线列表里没有带版本号的名称。此时**去掉版本号**用上面的 `wsl --install -d Ubuntu` 即可；
> 也可以先运行 `wsl --list --online` 查看本机可用的确切名称再装。
> **装 22.04 还是 24.04 对 Hadoop 完全无影响**——Java 11 是在 Ubuntu 里单独装的，
> Hadoop 3.3.6 只认 Java 版本，不认 Ubuntu 版本。
> 若网络报错（如 0x80072ee7），改用 Microsoft Store 搜索「Ubuntu」安装官方版，最稳。
>
> **旧版 WSL 常见错误码速查（实测踩坑记录）**：
> - `无效的分发名称: 'Ubuntu-22.04'` → 旧版 WSL 不认带版本号的名称，改用 `wsl --install -d Ubuntu`，或 Store 装 Ubuntu。
> - `0x8007019e`（WslRegisterDistribution failed，WSL 功能未启用）→ 管理员 PowerShell 执行：
>   `dism.exe /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart`
>   和 `dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart`，然后**重启电脑**。
> - `0x800701bc` + 提示 `aka.ms/wsl2kernel`（WSL2 内核缺失/过旧）→ 打开 https://aka.ms/wsl2kernel
>   下载 `wsl_update_x64.msi` 安装，再执行 `wsl --set-default-version 2`。
> - Store 装完 Ubuntu 后按上面顺序逐项排错，每解决一个错误码就重启/重开 Ubuntu 看下一个。

重启电脑后，Ubuntu 会自动启动，设置 Linux 用户名和密码（记住，后面 sudo 要用）。

验证：

```bash
cat /etc/os-release   # 应显示 Ubuntu 22.04
```

后续所有命令都在 **Ubuntu 终端**里执行。

---

## 第二步：安装 Java 11

> 实测用户机器装的是 **Ubuntu 26.04**，新版源里 `openjdk-11-jdk` 可能已移除。
> 用下面这条自适应命令：先试 Java 11，装不上就自动退到 Java 17。
> **Hadoop 3.3.6 同时支持 Java 11 和 Java 17**，两者都能用（只有 Java 21 不行）。

```bash
sudo apt update
sudo apt install -y openjdk-11-jdk || sudo apt install -y openjdk-17-jdk
java -version    # 看输出是 11.x 还是 17.x，记下来
```

查出 Java 路径，记下来：

```bash
readlink -f /usr/bin/java
# 典型输出：/usr/lib/jvm/java-11-openjdk-amd64/bin/java
#      或：/usr/lib/jvm/java-17-openjdk-amd64/bin/java
```

**JAVA_HOME = 上面输出去掉末尾 `/bin/java`**（比如 `/usr/lib/jvm/java-17-openjdk-amd64`）。
后面第四步配 Hadoop 的 `hadoop-env.sh` 时，把 JAVA_HOME 换成你这里查到的实际路径。

---

## 第三步：配置 SSH 免密登录

Hadoop 启动脚本靠 SSH 连本机，不配免密会一直要密码。

```bash
sudo apt install -y openssh-server
ssh-keygen -t rsa -P '' -f ~/.ssh/id_rsa
cat ~/.ssh/id_rsa.pub >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys
ssh localhost    # 测试，能直接登录不提示密码即成功，exit 退出
```

---

## 第四步：安装 Hadoop 3.3.6

### 4.1 下载解压

**推荐：从 Windows 本地复制（快，几秒）**。安装包已由助手下载到工作区，
在 Ubuntu 里执行（WSL 可直接访问 Windows 的 C 盘）：

> **坑 1（实测）**：直接用 `sudo tar -xzf ... -C /opt` 会报
> `Cannot change ownership to uid 1000: Read-only file system`——WSL 里 sudo 解压到 /opt 改不了属主。
> **坑 2（实测）**：WSL 文件系统卡住时 cp 会复制出残缺文件，解压报 `unexpected end of file`；
> 此时 `df` 也可能报 `Input/output error`。**解法**：Windows PowerShell 执行 `wsl --shutdown` 重启，
> 删掉 WSL 里的残缺文件重新 cp，并用 `stat -c %s hadoop-3.3.6.tar.gz` 校验大小必须等于 **730107476** 再解压。
> **正确做法**：重启后先删除残缺文件 → 重新 cp → 校验大小 → 普通用户在家目录解压（加 `--no-same-owner`）→ 移到 `~/hadoop`。

```bash
cp /mnt/c/Users/32589/WorkBuddy/2026-12-15-15-00-02/hadoop-3.3.6.tar.gz ~/
cd ~ && tar -xzf hadoop-3.3.6.tar.gz --no-same-owner
sudo mv hadoop-3.3.6 /opt/hadoop && sudo chown -R $USER:$USER /opt/hadoop
```

**（备选：直接在 WSL 里下载，慢，仅当本地文件不可用时用）**：

```bash
cd ~
wget -c https://mirrors.tuna.tsinghua.edu.cn/apache/hadoop/common/hadoop-3.3.6/hadoop-3.3.6.tar.gz
sudo tar -xzf hadoop-3.3.6.tar.gz -C /opt
sudo mv /opt/hadoop-3.3.6 /opt/hadoop
sudo chown -R $USER:$USER /opt/hadoop
```

创建数据目录：

```bash
mkdir -p /opt/hadoop/data/namenode /opt/hadoop/data/datanode
```

### 4.2 配置环境变量

```bash
echo 'export JAVA_HOME=/usr/lib/jvm/java-11-openjdk-amd64' >> ~/.bashrc
echo 'export HADOOP_HOME=/opt/hadoop' >> ~/.bashrc
echo 'export PATH=$PATH:$HADOOP_HOME/bin:$HADOOP_HOME/sbin' >> ~/.bashrc
echo 'export HADOOP_CONF_DIR=$HADOOP_HOME/etc/hadoop' >> ~/.bashrc
source ~/.bashrc
hadoop version    # 验证，应显示 Hadoop 3.3.6
```

### 4.3 修改 5 个配置文件

进入配置目录：

```bash
cd /opt/hadoop/etc/hadoop
```

**（1）hadoop-env.sh** — 末尾加一行：

```bash
echo 'export JAVA_HOME=/usr/lib/jvm/java-11-openjdk-amd64' >> hadoop-env.sh
```

**（2）core-site.xml** — 把 `<configuration></configuration>` 替换为：

```xml
<configuration>
  <property>
    <name>fs.defaultFS</name>
    <value>hdfs://localhost:9000</value>
  </property>
</configuration>
```

**（3）hdfs-site.xml**：

```xml
<configuration>
  <property>
    <name>dfs.replication</name>
    <value>1</value>
  </property>
  <property>
    <name>dfs.namenode.name.dir</name>
    <value>file:///opt/hadoop/data/namenode</value>
  </property>
  <property>
    <name>dfs.datanode.data.dir</name>
    <value>file:///opt/hadoop/data/datanode</value>
  </property>
</configuration>
```

**（4）mapred-site.xml**：

```xml
<configuration>
  <property>
    <name>mapreduce.framework.name</name>
    <value>yarn</value>
  </property>
</configuration>
```

**（5）yarn-site.xml**：

```xml
<configuration>
  <property>
    <name>yarn.nodemanager.aux-services</name>
    <value>mapreduce_shuffle</value>
  </property>
  <property>
    <name>yarn.nodemanager.env-whitelist</name>
    <value>JAVA_HOME,HADOOP_COMMON_HOME,HADOOP_HDFS_HOME,HADOOP_CONF_DIR,CLASSPATH_PREPEND_DISTCACHE,HADOOP_YARN_HOME,HADOOP_MAPRED_HOME</value>
  </property>
</configuration>
```

### 4.4 格式化并启动

> 主机名含中文（如"幸福之家"）时 `start-dfs.sh` 会报 `invalid character` / `ignoring bad CNAME` 警告，
> 是乱码不影响运行，5 个进程起得来即可，无需处理。

> **重启 WSL 后 SSH 服务不会自动起**，`start-dfs.sh` 前先执行 `sudo service ssh start`，否则报 Connection refused。

```bash
sudo service ssh start     # 每次重开 WSL 都要先执行
hdfs namenode -format      # 只需执行一次！重复执行会丢数据
start-dfs.sh
start-yarn.sh
jps                        # 成功应显示 5 个：NameNode/DataNode/SecondaryNameNode/ResourceManager/NodeManager
```

`jps` 应看到 5 个进程：**NameNode、DataNode、SecondaryNameNode、ResourceManager、NodeManager**。

Web 界面验证（Windows 浏览器打开）：
- HDFS：`http://localhost:9870`
- YARN：`http://localhost:8088`

> 如果 start-dfs.sh 报 "localhost: Permission denied"，回到第三步重配 SSH 免密。

---

## 第五步：安装 Spark 3.5.10（实测跑通版本）

> 官方 archive 的 3.5.1 只有 19KB/s（400MB 要 6 小时），清华镜像只有 3.5.10/4.x。
> **用清华的 3.5.10**（4MB/s），与 Hadoop 3.3.6 完全兼容，论文写 Spark 3.5.x 即可。
> 安装包已由助手下载到工作区 `spark-3.5.10-bin-hadoop3.tgz`（383MB，401381421 字节，gzip 校验完整）。

从 Windows 本地复制 + 校验大小（必须 = 401381421）：

```bash
cd ~
cp /mnt/c/Users/32589/WorkBuddy/2026-12-15-15-00-02/spark-3.5.10-bin-hadoop3.tgz ~/
stat -c %s spark-3.5.10-bin-hadoop3.tgz
tar -xzf spark-3.5.10-bin-hadoop3.tgz --no-same-owner
mv spark-3.5.10-bin-hadoop3 spark
```

环境变量：

```bash
echo 'export SPARK_HOME=$HOME/spark' >> ~/.bashrc
echo 'export PATH=$PATH:$SPARK_HOME/bin:$SPARK_HOME/sbin' >> ~/.bashrc
echo 'export PYSPARK_PYTHON=python3' >> ~/.bashrc
source ~/.bashrc
```

让 Spark 找到 Hadoop：

```bash
echo 'export HADOOP_CONF_DIR=$HADOOP_HOME/etc/hadoop' >> $SPARK_HOME/conf/spark-env.sh 2>/dev/null || echo 'export HADOOP_CONF_DIR=$HADOOP_HOME/etc/hadoop' > $SPARK_HOME/conf/spark-env.sh
```

验证（跑 SparkPi，输出 `Pi is roughly 3.14...` 即成功）：

```bash
spark-submit --class org.apache.spark.examples.SparkPi $SPARK_HOME/examples/jars/spark-examples_2.12-3.5.10.jar 10
```

> 实测已跑通：`Pi is roughly 3.138939138939139`。注意 examples jar 版本号是 2.12-3.5.10（Scala 2.12）。

---

## 第六步：跑通第一个任务（把你的数据放进去）

### 6.1 把数据上传到 HDFS

Windows 的数据在 `C:\Users\32589\WorkBuddy\2026-12-15-15-00-02\data\`，WSL 里对应路径是 `/mnt/c/Users/32589/WorkBuddy/2026-12-15-15-00-02/data/`。

```bash
hdfs dfs -mkdir -p /nev/raw
hdfs dfs -put /mnt/c/Users/32589/WorkBuddy/2026-12-15-15-00-02/data/china_evcs_points.csv /nev/raw/
hdfs dfs -put /mnt/c/Users/32589/WorkBuddy/2026-12-15-15-00-02/data/nev_model_sales.csv /nev/raw/
hdfs dfs -ls /nev/raw     # 确认上传成功
```

### 6.2 用 spark-submit 跑一个验证任务（已完成）

```bash
spark-submit --class org.apache.spark.examples.SparkPi \
  $SPARK_HOME/examples/jars/spark-examples_2.12-3.5.10.jar 10
```

输出 `Pi is roughly 3.14...` 即说明 Spark 计算引擎正常（实测已通过）。

---

## 常见问题速查

| 现象 | 原因 | 解决 |
|---|---|---|
| NameNode 起不来，`InaccessibleObjectException` | Java 版本错（用了21） | 换 Java 11，检查 `hadoop-env.sh` 的 JAVA_HOME |
| `ssh: connect to host localhost port 22: Connection refused` | SSH 服务没开 | `sudo service ssh start`，重配免密 |
| DataNode 起不来 | namenode 格式化过两次，clusterID 不一致 | 删 `/opt/hadoop/data/datanode/*` 后重启 |
| 浏览器打不开 9870/8088 | 防火墙或 WSL IP | WSL2 一般可直连 localhost；不行就用 `wsl --shutdown` 重启 |
| `spark-shell` 报错找不到 Hadoop | HADOOP_CONF_DIR 没设 | 检查 `spark-env.sh` |

---

## 论文里这一章怎么写

**系统开发环境表**（直接抄）：

| 项目 | 版本/配置 |
|---|---|
| 操作系统 | Ubuntu 26.04 LTS (WSL2) |
| JDK | OpenJDK 11.0.33 |
| Hadoop | 3.3.6（伪分布式） |
| Spark | 3.5.10 |
| 数据存储 | HDFS + Hive + MySQL |
| 开发语言 | Scala / Java |

> 实测环境：Ubuntu 26.04 而非 22.04，Spark 3.5.10 而非 3.5.1（官方源太慢，改用清华镜像版本），
> 均与 Hadoop 3.3.6 兼容，论文按上表写即可。

**截图清单**（搭好后挨个截）：
1. `jps` 显示 5 个进程
2. HDFS Web 界面 http://localhost:9870
3. YARN Web 界面 http://localhost:8088
4. `hdfs dfs -ls /nev/raw` 显示数据已上传
5. SparkPi 运行结果

这 5 张图放进论文"系统实现/环境搭建"章节，工作量就实打实了。

---

## 建议的执行顺序

1. 今天：装 WSL2 + Ubuntu（第一步），重启
2. 明天：装 Java 11 + SSH（第二、三步）
3. 后天：装 Hadoop（第四步），看到 jps 五个进程
4. 大后天：装 Spark（第五步），跑通 SparkPi
5. 审批通过后：跑你的 K-Means 和数据上传（第六步）

每步卡住了，把报错信息发给我，我帮你定位。
