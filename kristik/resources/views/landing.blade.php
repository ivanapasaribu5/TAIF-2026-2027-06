<!doctype html>
<html lang="{{ str_replace('_', '-', app()->getLocale()) }}" class="h-100">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1, shrink-to-fit=no">
    <meta name="description" content="">
    <meta name="author" content="Mark Otto, Jacob Thornton, and Bootstrap contributors">
    <meta name="generator" content="Jekyll v4.0.1">
    <title>DiTenun WebApp</title>
  
    <link rel="canonical" href="https://getbootstrap.com/docs/4.5/examples/sticky-footer/">
  
    <link href="{{ asset('css/app.css') }}" rel="stylesheet">
    <link rel="apple-touch-icon" href="/docs/4.5/assets/img/favicons/apple-touch-icon.png" sizes="180x180">
    <link rel="icon" href="/docs/4.5/assets/img/favicons/favicon-32x32.png" sizes="32x32" type="image/png">
    <link rel="icon" href="/docs/4.5/assets/img/favicons/favicon-16x16.png" sizes="16x16" type="image/png">
    <link rel="manifest" href="/docs/4.5/assets/img/favicons/manifest.json">
    <link rel="mask-icon" href="/docs/4.5/assets/img/favicons/safari-pinned-tab.svg" color="#563d7c">
    <link rel="icon" href="{{asset('img/favicon.ico')}}">
    <meta name="msapplication-config" content="/docs/4.5/assets/img/favicons/browserconfig.xml">
    <meta name="theme-color" content="#563d7c">
  
    <style>
      .bd-placeholder-img {
      font-size: 1.125rem;
      text-anchor: middle;
      -webkit-user-select: none;
      -moz-user-select: none;
      -ms-user-select: none;
      user-select: none;
      }
  
      @media (min-width: 768px) {
      .bd-placeholder-img-lg {
      font-size: 3.5rem;
      }
      }
    </style>
    <link href="{{ asset('css/style.css') }}" rel="stylesheet">
    <script src="{{ asset('js/app.js') }}"></script>
  </head>
  <nav class="navbar navbar-expand-md navbar-light bg-white shadow-sm flex-md-nowrap">
    <a class="navbar-brand" href="{{ url('/') }}">
        <strong>DiTenun</strong>WebApp
    </a>
    <button class="navbar-toggler" type="button" data-toggle="collapse" data-target="#navbarSupportedContent" aria-controls="navbarSupportedContent" aria-expanded="false" aria-label="{{ __('Toggle navigation') }}">
      <span class="navbar-toggler-icon"></span>
    </button>
  
    <div class="collapse navbar-collapse" id="navbarSupportedContent">
      <!-- Left Side Of Navbar -->
      <ul class="navbar-nav mr-auto">
  
      </ul>
  
      <!-- Right Side Of Navbar -->
      <ul class="navbar-nav ml-auto">
        <!-- Authentication Links -->
        @guest
          @if (Route::has('register'))
            <li class="nav-item">
              <a class="nav-link" href="{{ route('register') }}">{{ __('Daftar') }}</a>
            </li>
          @endif
          <li class="nav-item">
            <a class="nav-link" href="{{ route('login') }}">{{ __('Masuk') }}</a>
          </li>
        @else
          <li class="nav-item dropdown">
            <a id="navbarDropdown" class="nav-link dropdown-toggle" href="#" role="button" data-toggle="dropdown" aria-haspopup="true" aria-expanded="false" v-pre>
              {{ Auth::user()->name }} <span class="caret"></span>
            </a>
  
            <div class="dropdown-menu dropdown-menu-right" aria-labelledby="navbarDropdown">
              <a class="dropdown-item" href="{{ route('logout') }}"
                  onclick="event.preventDefault();
                        document.getElementById('logout-form').submit();">
                {{ __('Logout') }}
              </a>
  
              <form id="logout-form" action="{{ route('logout') }}" method="POST" style="display: none;">
                @csrf
              </form>
            </div>
          </li>
        @endguest
      </ul>
    </div>
  </nav>

  <body class="d-flex flex-column h-100">
    <main role="main">
      <div class="jumbotron">
        <div class="container">
          <div class="row">
            <div class="tagline col-md-6">
              <h1>Header</h1>
              <p>Lorem ipsum dolor sit amet, consectetur adipiscing elit. 
                Mauris quis sodales risus, nec lacinia lorem. Suspendisse scelerisque eget mi at accumsan. 
                Curabitur sollicitudin neque eget porttitor maximus. </p>
              <div class="tagline-nav">
                <a href="{{ route('login') }}">Masuk</a>
                <a href="{{ route('register') }}">Daftar</a>
              </div>
            </div>
            <div class="showcase-wrapper col-md-6">
              <div class="showcase-main">
                <div class="showcase-img"></div>
              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="top-content">
        <div class="container">
          <div class="row">
            <div class="col-md-8">
              <div class="content-text">
                <h2>Value Preposition 1</h2>
                <p>
                  Lorem ipsum dolor sit amet, consectetur adipiscing elit. 
                  Mauris quis sodales risus, nec lacinia lorem. Suspendisse scelerisque eget mi at accumsan.
                </p>
              </div>
            </div>
            <div class="col-md-4">
              <div class="content-img">
                <img src="{{ asset('img/valprep1.jpg') }}" alt="">
              </div>
            </div>
          </div>
          <div class="row">
            <div class="col-md-4">
              <div class="content-img">
              <img src="{{ asset('img/valprep2.jpg') }}" alt="">
              </div>
            </div>
            <div class="col-md-8">
              <div class="content-text">
                <h2>Value Preposition 2</h2>
                <p>
                  Aliquam commodo risus eu tincidunt facilisis. 
                  Curabitur euismod vehicula dui nec posuere. Sed ac scelerisque arcu. 
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </main>

    <footer class="footer mt-auto py-3">
      <div class="container">
        <span class="text-muted">DiTenun &#64; 2020.</span>
      </div>
    </footer>
  </body>
</html>


@section('content')

@endsection