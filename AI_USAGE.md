# bpass · Авторство та використання ШІ / Authorship and AI use

## Українська

Я, [ScavyXYZ](https://github.com/ScavyXYZ), розподілив роботу над bpass так.

| Частина проєкту | Хто що робив |
|---|---|
| Нейромережі та інференс | Я написав код інференсу моделей і відповідав за всю роботу з нейромережами в bpass, від підготовки кадрів до обробки результатів розпізнавання й перевірки живості обличчя. |
| Фронтенд | ШІ написав код вебінтерфейсу, зокрема консолі оператора, екранів терміналів, каси та демонстраційного екрана. |
| Бекенд | ШІ написав серверний код поза модулем інференсу. Я перевіряв цей код. |

Під час подальших доопрацювань ШІ також допомагав змінювати й тестувати логіку розпізнавання та захисту від фото. У проєкті використано [готові моделі](models/README.md), які мають власних авторів.

## English

I’m [ScavyXYZ](https://github.com/ScavyXYZ). Here’s how I divided the work on bpass.

| Project area | Contributions |
|---|---|
| Neural networks and inference | I wrote the model inference code and was responsible for all neural network work in bpass, from preparing video frames to processing face recognition and liveness results. |
| Frontend | AI wrote the web interface code, including the operator console, terminal screens, checkout and demo dashboard. |
| Backend | AI wrote the server code outside the inference module. I reviewed that code. |

During later revisions, AI also helped modify and test face recognition and photo spoof detection. The project uses [pretrained models](models/README.md) credited to their respective authors.
